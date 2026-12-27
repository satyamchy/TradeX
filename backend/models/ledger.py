"""User-scoped SQLAlchemy operations shared by paper trading and Guardian."""
from contextlib import contextmanager
from copy import deepcopy
from datetime import datetime, timezone, timedelta
from config.settings import activity_retention_days
from threading import RLock
from sqlalchemy import select, or_
from sqlalchemy.orm import Session
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from models import trading as t
from models.accounts import UserSettings


WALLET_POLICY = {"allocation","loss","dailyLimit","limit","trailing","requireApproval","strategy"}


class Ledger:
    def __init__(self, engine, uid):
        self.engine, self.uid = engine, uid
        self.lock = RLock()
        # One server owns the database worker lock. Cache only committed desk state.
        self.cache = {}

    @contextmanager
    def transaction(self):
        with self.lock:
            with Session(self.engine) as conn, conn.begin():
                tx = Transaction(conn,self.uid,self.cache)
                yield tx
            self.cache.update(tx.pending)


class Transaction:
    def __init__(self, conn, uid, cache=None):
        self.conn, self.uid = conn, uid
        self.cache = cache if cache is not None else {}
        self.pending = {}
        self.insert = pg_insert if conn.get_bind().dialect.name == "postgresql" else sqlite_insert

    def query(self, table, *cols):
        return select(*(cols or [table])).where(table.c.user_id == self.uid)

    def add(self, table, **values):
        self.conn.execute(table.insert().values(user_id=self.uid, **values))

    def put(self, table, keys, **values):
        stmt = self.insert(table).values(user_id=self.uid, **keys, **values)
        self.conn.execute(stmt.on_conflict_do_update(
            index_elements=["user_id",*keys],set_={**values,"updated_at":datetime.now(timezone.utc)}))

    def claim(self, operation, key):
        stmt = self.insert(t.requests).values(user_id=self.uid,operation=operation,request_key=str(key))
        return self.conn.execute(stmt.on_conflict_do_nothing().returning(t.requests.c.id)).scalar() is not None

    def state(self, table, field, key):
        ref = (table if table == t.preferences else table.name,key)
        if ref not in self.cache and ref not in self.pending:
            if table == t.preferences:
                if key == "providers":
                    value = self.conn.scalar(self.query(t.providers, t.providers.c.state))
                else:
                    value = self.settings().preferences.get(key)
            else:
                value = self.conn.scalar(self.query(table,table.c.state).where(table.c[field]==key))
            self.pending[ref] = value
        return deepcopy(self.pending.get(ref,self.cache.get(ref)))

    def save(self, table, field, key, state):
        ref = (table if table == t.preferences else table.name,key)
        if state != self.pending.get(ref,self.cache.get(ref)):
            if table == t.preferences:
                if key == "providers":
                    self.put(t.providers, {}, state=state)
                else:
                    row = self.settings()
                    row.preferences = {**row.preferences, key: state}
            else:
                self.put(table,{field:key},state=state)
            self.pending[ref] = deepcopy(state)

    def settings(self):
        if hasattr(self,"_settings"):
            return self._settings
        row = self.conn.get(UserSettings, self.uid, with_for_update=True)
        if row is None:
            row = UserSettings(user_id=self.uid, preferences={})
            self.conn.add(row)
            self.conn.flush()
        self._settings = row
        return row

    def wallet(self, name):
        state = self.state(t.wallets,"name",name)
        if state is not None:
            state.update(self.state(t.preferences,"name","wallet_"+name) or {})
        return state

    def save_wallet(self, name, state):
        policy = {k:v for k,v in state.items() if k in WALLET_POLICY}
        if policy:
            self.save(t.preferences,"name","wallet_"+name,policy)
        self.save(t.wallets,"name",name,{k:v for k,v in state.items() if k not in WALLET_POLICY})

    def guardian(self, key):
        return self.state(t.guardian,"position_ref",key)

    def save_guardian(self, key, state):
        self.save(t.guardian,"position_ref",key,state)

    def event(self, source, wallet, trace, row, **extra):
        if source in ("ai","research") and row.get("symbol") and not row.get("scan_id"):
            from models.wallet import research
            research(self,trace,row)
        fields = {k:row.get(k) for k in ("action","symbol","quantity","price","pnl")}
        details = {k:v for k,v in row.items() if k not in fields}
        details["_scale"] = {k:len(str(row[k]).partition(".")[2]) for k in ("price","pnl")
                             if isinstance(row.get(k),str)}
        details["_fields"] = [k for k in fields if k in row]
        # Consecutive writes can share a clock tick. Preserve commit order even on coarse clocks.
        if "created_at" not in extra:
            at=datetime.now(timezone.utc)
            previous=self.pending.get("last_event",self.cache.get("last_event"))
            if previous and at<=previous:
                at=previous+timedelta(microseconds=1)
            self.pending["last_event"]=extra["created_at"]=at
        table = t.events if source in ("paper","guardian") else t.research_events
        self.add(table,source=source,wallet=wallet,position_ref=trace,details=details,**fields,**extra)
        self.pending[("history",wallet)] = None
        if source=="guardian":
            self.pending[("recent",None)] = None

    def history(self, source, wallet=None, trace=None, scope=None):
        e = t.events.c
        q = self.query(t.events).where(e.source==source).order_by(e.created_at.desc(),e.id.desc())
        if wallet:
            q = q.where(e.wallet==wallet)
        if trace:
            q = q.where(e.position_ref==trace).limit(100)
        if scope:
            q = q.where(or_(e.position_ref.startswith(scope+":"),~e.position_ref.contains(":")),
                        e.action.in_(["Paper LIMIT filled","Broker sell update","Broker exposure closed"])).limit(8)
        output = []
        for row in self.conn.execute(q).mappings():
            data = dict(row["details"])
            scales = data.pop("_scale",{})
            for field in data.pop("_fields"):
                value = row[field]
                if field in scales:
                    value = format(value,f".{scales[field]}f")
                elif field in ("price","pnl") and value is not None:
                    value = float(value)
                data[field] = value
            output.append(data)
        return output

    def cached_history(self, wallet=None, scope=None):
        key = ("history",wallet) if wallet else ("recent",None)
        if scope and self.cache.get("scope") != scope:
            self.pending[key] = None
            self.pending["scope"] = scope
        result = self.pending.get(key,self.cache.get(key))
        if result is None:
            result = self.history("paper",wallet=wallet) if wallet else self.history("guardian",scope=scope)
            self.pending[key] = result
        return deepcopy(result)

    def recent_activity(self):
        return list(self.conn.scalars(self.query(t.logs, t.logs.c.details).order_by(t.logs.c.created_at.desc()).limit(100)))

    def log(self, row, **extra):
        self.add(t.logs,details=row,**extra)
        now = datetime.now(timezone.utc)
        days = activity_retention_days()
        if days > 0 and self.cache.get("pruned") != now.date():
            self.conn.execute(t.logs.delete().where(t.logs.c.user_id==self.uid,
                              t.logs.c.created_at < now-timedelta(days=days)))
            self.pending["pruned"] = now.date()



@contextmanager
def desk_worker_lock(engine):
    """Requires a direct PostgreSQL connection or session-mode pooler."""
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        acquired = conn.exec_driver_sql("SELECT pg_try_advisory_lock(745820917)").scalar_one()
        try:
            yield acquired
        finally:
            if acquired:
                try:
                    conn.exec_driver_sql("SELECT pg_advisory_unlock(745820917)")
                except Exception:
                    conn.invalidate()
                    raise
