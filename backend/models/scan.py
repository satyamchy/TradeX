"""Immutable scan metrics with separately stored research and a bounded chart cache."""
from collections import OrderedDict
from threading import Lock
from datetime import datetime, timezone
import json
from config.settings import chart_cache_limits
from time import monotonic
import zlib
from sqlalchemy import and_, update
from models import trading as t
from models.journey import scanned
from uuid import uuid4


def metrics(row):
    return {k:v for k,v in row.items() if k not in ("scanId","symbol","analysis","journey_id")}


class Store:
    def __init__(self, paper):
        self.paper = paper
        self.analysis_lock = Lock()
        self.charts = OrderedDict()
        self.ttl, self.limit = chart_cache_limits()
        with paper.transaction() as db:
            db.conn.execute(update(t.analyses).where(t.analyses.c.user_id==db.uid,
                t.analyses.c.request_key.like("brief:%"),t.analyses.c.status.in_(("RUNNING","QUEUED")))
                .values(status="INTERRUPTED"))
            for scan in db.conn.execute(db.query(t.runs).where(t.runs.c.status=="RUNNING")).mappings():
                db.put(t.runs,{"id":scan.id},status="INTERRUPTED",
                       details={**scan.details,"stage":"Server restarted"})

    def prune(self):
        while self.charts and (len(self.charts)>self.limit or next(iter(self.charts.values()))[0]<=monotonic()):
            self.charts.popitem(last=False)

    def save(self, status, rows=None, charts=None):
        key = status["id"]
        summary = {k:v for k,v in status.items() if k not in ("id","status")}
        with self.paper.transaction() as db:
            # Insert new scans by server-generated ID. An update can only address our own run.
            stmt = db.insert(t.runs).values(user_id=db.uid,id=key,status=status["status"],details=summary)
            db.conn.execute(stmt.on_conflict_do_update(index_elements=["id"],where=t.runs.c.user_id==db.uid,
                set_={"status":status["status"],"details":summary,"updated_at":datetime.now(timezone.utc)}))
            if rows:
                db.put(t.sessions, {"id":key}, kind="SCAN", state={})
                records = [dict(user_id=db.uid, id=uuid4().hex, scan_id=key, symbol=r["symbol"],
                                ordinal=i, metrics=metrics(r)) for i,r in enumerate(rows)]
                db.conn.execute(t.results.insert(), records)
                db.conn.execute(t.stock_journeys.insert(), [
                    scanned(db.uid,key,r["id"],r["symbol"],r["metrics"]) for r in records])
                db.conn.execute(t.research_events.insert(),[
                    dict(user_id=db.uid,source="discovery",position_ref=key,symbol=row["symbol"],
                         action="Shortlisted" if row.get("selected") else "Screen rejected",
                         created_at=datetime.now(timezone.utc),
                         details=dict(module="M1",scan_id=key,provider=row.get("provider"),score=row.get("score"),
                                      reason=row.get("reason"),conditions=row.get("conditions"),rank=row.get("rank")))
                    for row in rows])
        if charts and self.limit and self.ttl:
            packed = {symbol:zlib.compress(json.dumps(bars,separators=(",",":")).encode(),1)
                      for symbol,bars in charts.items()}
            with self.paper.ledger.lock:
                for symbol,data in packed.items():
                    self.charts[key,symbol] = (monotonic()+self.ttl,data)
                self.prune()

    def history(self):
        with self.paper.transaction() as db:
            q = db.query(t.runs).order_by(t.runs.c.created_at.desc()).limit(30)
            return [dict(r.details,id=r.id,status=r.status) for r in db.conn.execute(q).mappings()]

    def get(self,key):
        with self.paper.transaction() as db:
            r = db.conn.execute(db.query(t.runs).where(t.runs.c.id==key)).mappings().first()
            if not r:
                raise KeyError(key)
            return dict(r.details,id=r.id,status=r.status)

    def rows(self,key,symbol=None):
        with self.paper.transaction() as db:
            r,c,a = t.results.c,t.candidates.c,t.analyses.c
            q = db.query(t.results,r.symbol,r.metrics,a.result,r.id).outerjoin(
                t.candidates,and_(c.user_id==r.user_id,c.result_id==r.id)).outerjoin(
                t.analyses,and_(a.user_id==c.user_id,a.candidate_id==c.id,a.status=="COMPLETED")
            ).where(r.scan_id==key).order_by(r.ordinal,a.completed_at.desc())
            if symbol:
                q = q.where(r.symbol==symbol)
            output = {}
            records = db.conn.execute(q).all()
            keys = {values["analysisKey"] for _,values,_,_ in records if values.get("analysisKey")}
            linked = dict(db.conn.execute(db.query(t.analyses,a.request_key,a.result).where(
                a.request_key.in_(keys),a.status=="COMPLETED")).all()) if keys else {}
            for name,values,analysis,jid in records:
                if name in output:
                    continue
                output[name] = dict(values,scanId=key,symbol=name,journey_id=jid)
                if values.get("analysisKey"):
                    analysis = linked.get(values["analysisKey"])
                if analysis:
                    output[name].update(analysis=analysis,module2="Completed")
            return list(output.values())

    def cached_bars(self,key,symbol):
        with self.paper.ledger.lock:
            self.prune()
            entry = self.charts.get((key,symbol))
        return json.loads(zlib.decompress(entry[1])) if entry else []

    def detail(self,key,symbol):
        rows = self.rows(key,symbol)
        if not rows:
            raise KeyError(symbol)
        bars = self.cached_bars(key,symbol)
        return dict(row=rows[0],bars=bars,expired=not bars)

    def update(self,key,row):
        with self.paper.transaction() as db:
            r = t.results.c
            db.conn.execute(update(t.results).where(r.user_id==db.uid,r.scan_id==key,
                r.symbol==row["symbol"]).values(metrics=metrics(row)))

    def profiles(self,name=None,q=None):
        with self.paper.transaction() as db:
            profiles = db.state(t.preferences,"name","profiles") or {}
            if name:
                profiles[name] = q.model_dump(mode="json")
                db.save(t.preferences,"name","profiles",profiles)
            return profiles


class Selection:
    """M1 repository for one shortlisted stock, referencing the immutable scanner result."""
    def __init__(self, db, result_id):
        self.db, self.result_id = db,result_id

    def create_batch(self,batch,symbols,owner_id,*,exchange,horizon):
        self.db.add(t.batches,id=str(batch.batch_id),details=dict(symbols=symbols,exchange=exchange,
                    horizon=horizon,status=batch.status.value,mode="MANUAL"))
        for item in batch.candidates:
            self.db.add(t.candidates,id=str(item.candidate_id),batch_id=str(batch.batch_id),
                        result_id=self.result_id,instrument=item.instrument.model_dump(mode="json"),input_delta={})

def completed_assessment(db, analysis_id):
    a = t.analyses.c
    return db.conn.scalar(db.query(t.analyses,a.result).where(
        a.id==str(analysis_id),a.status=="COMPLETED",a.request_key.like("brief:%")))


def prior_analysis(db, key):
    return db.conn.execute(db.query(t.analyses).where(t.analyses.c.request_key == key)).mappings().first()


def candidate_for_scan(db, row, key):
    result_id = db.conn.scalar(db.query(t.results, t.results.c.id).where(
        t.results.c.scan_id == row["scanId"], t.results.c.symbol == row["symbol"]))
    if not result_id:
        raise KeyError(key)
    candidate = db.conn.scalar(db.query(t.candidates, t.candidates.c.id).where(t.candidates.c.result_id == result_id))
    return result_id, candidate


def save_analysis(db, key, report_id, existing, values):
    if existing:
        db.conn.execute(update(t.analyses).where(t.analyses.c.user_id==db.uid,
            t.analyses.c.request_key==key).values(**values,updated_at=datetime.now(timezone.utc)))
    else:
        db.add(t.analyses, id=report_id, request_key=key, **values)


def manual_candidate(db, request):
    from uuid import uuid4
    batch, candidate = str(uuid4()), str(uuid4())
    d = request.discovery
    db.add(t.batches,id=batch,details=dict(symbols=[d.symbol],exchange=d.exchange,
           horizon=d.trading_horizon,status="COMPLETED",mode="MANUAL"))
    db.add(t.candidates,id=candidate,batch_id=batch,result_id=None,
           instrument=dict(symbol=d.symbol,exchange=d.exchange,security_id=d.security_id,
                           trading_symbol=d.symbol,segment="NSE_EQ",analysis_ticker=d.symbol+".NS"),
           input_delta={})
    return candidate



def latest_intraday_assessment(db, symbol, since):
    """Only completed research for this account and trading day."""
    a = t.analyses.c
    return db.conn.scalar(db.query(t.analyses,a.result).where(
        a.status=="COMPLETED",a.request_key.like("brief:%"),a.completed_at>=since,
        a.result["symbol"].as_string()==symbol,a.result["trading_horizon"].as_string()=="INTRADAY"
    ).order_by(a.completed_at.desc(),a.id.desc()).limit(1))
