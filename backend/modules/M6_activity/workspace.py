"""User-scoped projections of durable desk events. No synthetic lifecycle steps."""
from datetime import timezone,datetime,timedelta,time
from uuid import uuid4
from time import perf_counter
from fastapi.encoders import jsonable_encoder
from sqlalchemy import or_, select
from app.trading.nse_session import IST
from app.desk.strategy import evaluate, backtest
from models import trading as t


def research(desk,q,data,test):
    start = perf_counter()
    result = (backtest if test else evaluate)(q,data)
    trace = q.journey or uuid4().hex
    output = {k:v for k,v in result.items() if k not in ("history","trades")}
    if test:
        output["sample"] = len(result["trades"])
    with desk.paper.transaction() as db:
        db.event("research",None,trace,dict(symbol=q.symbol,module="M6" if test else "M3",
            action="Backtest" if test else "Signal evaluated",decision_id=uuid4().hex,
            input=q.model_dump(mode="json"),output=jsonable_encoder(output),
            provider=data["source"],ms=round((perf_counter()-start)*1000,2)))
    return {**result,"correlation_id":trace,"source":data["source"],"fetchedAt":data.get("fetchedAt")}


def clean(value):
    if isinstance(value,dict):
        return {k:clean(v) for k,v in value.items() if not k.startswith("_") and
                not any(s in k.lower() for s in ("password","secret","api_key","authorization","credential","access_token","cookie"))}
    if isinstance(value,list):
        return [clean(v) for v in value]
    return value


def timeline(desk,symbol=None,trace=None,offset=0,limit=150,day=None,inbox=False):
    with desk.paper.transaction() as db:
        combined=db.query(t.events).union_all(db.query(t.research_events)).subquery()
        e=combined.c
        q=select(combined).where(or_(e.source.notin_(("guardian","broker")),~e.position_ref.contains(":"),
                                         e.position_ref.startswith(desk.guardian.scope+":")))
        if inbox:
            q=q.where(e.source!="market",e.action.notin_(("NO_TRADE","Screen rejected","AI connection test")))
        if day:
            start=datetime.combine(day,time.min,IST).astimezone(timezone.utc)
            q=q.where(e.created_at>=start,e.created_at<start+timedelta(days=1))
        if symbol:
            q=q.where(e.symbol==symbol)
        if trace:
            links=t.journeys.c
            link_query=db.query(t.journeys)
            if symbol:
                link_query=link_query.where(links.symbol==symbol)
            parent=db.conn.scalar(link_query.with_only_columns(links.parent).where(links.child==trace))
            if parent:
                q=q.where(e.position_ref.in_([trace,parent]))
            else:
                children=link_query.with_only_columns(links.child).where(links.parent==trace)
                q=q.where(or_(e.position_ref==trace,e.position_ref.in_(children)))
        records=db.conn.execute(q.order_by(e.created_at.desc(),e.id.desc()).offset(offset).limit(limit)).mappings()
        rows=[]
        for r in records:
            at=r.created_at
            if not at.tzinfo:
                at=at.replace(tzinfo=timezone.utc)
            details=clean(r.details)
            action=r.action or ""
            state=details.get("status")
            if not state:
                state=("WAITING FOR APPROVAL" if "approval required" in action.lower() else
                       "FAILED" if details.get("error") or "failed" in action.lower() else
                       "REJECTED" if "reject" in action.lower() else
                       "SKIPPED" if any(x in action.lower() for x in ("blocked","disabled","superseded")) else
                       "PENDING" if "pending" in action.lower() else "COMPLETED")
            item={**details,"id":r.id,"at":at.astimezone(IST).isoformat(timespec="seconds"),
                  "correlation_id":r.position_ref,"symbol":r.symbol,"action":action,
                  "channel":r.source,"wallet":r.wallet,"status":state}
            if r.source=="guardian":
                item["position_id"]=r.position_ref
            for k in ("price","quantity","pnl"):
                if r[k] is not None:
                    item[k]=str(r[k])
            if inbox:
                for key in ("input","output","report","conditions"):
                    item.pop(key,None)
            rows.append(item)
        seen=db.state(t.preferences,"name","inbox") or {}
        return {"rows":rows,"read":seen.get("read",[]),"more":len(rows)==limit}


def market_event(desk,q,data):
    bar=data["bars"][-1]
    key=f"{q.journey}:{q.symbol}:{q.source}:{q.minutes}:{bar['time']}:{q.fast}:{q.slow}"
    with desk.paper.transaction() as db:
        if db.claim("market-observation",key):
            db.event("market",None,q.journey,dict(module="M2",symbol=q.symbol,provider=data["source"],
                input=q.model_dump(mode="json"),output=jsonable_encoder(bar),action="Completed candle and indicators"))


def observe_broker(desk,book):
    """Record only the orders and fills actually observed in read-only broker snapshots."""
    from hashlib import sha256
    import json
    with desk.paper.transaction() as db:
        for name in ("Orders","Trades"):
            for item in book.get(name) or []:
                if not item.get("orderId") or not item.get("tradingSymbol"):
                    continue
                ref=desk.guardian.scope+":order:"+str(item["orderId"])
                fingerprint=sha256(json.dumps([ref,name,item],sort_keys=True,default=str).encode()).hexdigest()
                if db.claim("broker-observation",fingerprint):
                    db.event("broker",None,ref,dict(module="M6",symbol=item["tradingSymbol"],provider="Dhan",
                        action="Broker order observed" if name=="Orders" else "Broker trade observed",
                        order_id=item["orderId"],output=jsonable_encoder(item)))


def outcomes(desk):
    """Only attribute evidence observed before entry on explicitly linked journeys."""
    from decimal import Decimal
    from collections import defaultdict
    stats=defaultdict(list)
    with desk.paper.transaction() as db:
        e,l,r=t.events.c,t.journeys.c,t.research_events.c
        exits=db.query(t.events).where(e.source=="paper",e.pnl.is_not(None)).order_by(e.created_at.desc()).limit(500)
        records=db.conn.execute(exits).mappings().all()
        traces={item.position_ref for item in records}
        if not traces:
            return {"rows":[],"exits":0,"linked":0}
        parents={row.child:row.parent for row in db.conn.execute(db.query(t.journeys).where(l.child.in_(traces))).mappings()}
        entries={row.position_ref:row.created_at for row in db.conn.execute(db.query(t.events).where(
            e.position_ref.in_(traces),e.source=="paper",e.action.in_(["FILLED · BUY","FILLED · SELL"]))).mappings()}
        observations=defaultdict(list)
        if parents:
            q=db.query(t.research_events).where(r.position_ref.in_(list(parents.values())),
                 r.source.in_(["ai","research","discovery","market"])).order_by(r.created_at.desc())
            for row in db.conn.execute(q).mappings():
                observations[row.position_ref,row.symbol].append(row)
        linked=0
        for row in records:
            pnl=Decimal(str(row.pnl))
            stats["Strategy",row.details.get("strategy","Unknown")].append(pnl)
            stats["Exit reason",row.action].append(pnl)
            entry=entries.get(row.position_ref)
            if not entry:
                continue
            seen=set()
            for observation in observations[parents.get(row.position_ref),row.symbol]:
                if observation.created_at>entry:
                    continue
                info=observation.details
                output=info.get("output") or {}
                if observation.action=="Shortlisted":
                    label=("Shortlist",info.get("provider") or "Scanner")
                elif observation.source=="ai" and output.get("report"):
                    label=("Prior AI report",str(info.get("provider"))+" / "+str(info.get("model")))
                elif observation.action=="Signal evaluated":
                    sig=output.get("latest",{})
                    label=("Prior signal",str(sig.get("strategy"))+" · "+str(sig.get("side")))
                elif observation.source=="market" and output.get("rsi") is not None:
                    label=("Prior RSI","Below 30" if output["rsi"]<30 else "Above 70" if output["rsi"]>70 else "30–70")
                else:
                    continue
                if label[0] not in seen:
                    stats[label].append(pnl)
                    seen.add(label[0])
            linked+=bool(seen)
    rows=[]
    for (kind,label),values in stats.items():
        gains=sum(v for v in values if v>0)
        losses=-sum(v for v in values if v<0)
        rows.append(dict(group=kind,evidence=label,sample=len(values),losses=sum(v<0 for v in values),
            winRate=f"{sum(v>0 for v in values)/len(values):.1%}",pnl=str(round(sum(values),2)),
            expectancy=str(round(sum(values)/len(values),2)),profitFactor=str(round(gains/losses,2)) if losses else None))
    return {"rows":rows,"exits":len(records),"linked":linked}
