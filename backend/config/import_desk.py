"""One-time offline desk conversion. The active server never opens a legacy ledger."""
import json
import os
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4
from cryptography.fernet import Fernet
from sqlalchemy import select, func
from app.desk.ledger import Transaction
from app.desk.scanner.storage import metrics
from app.desk.worker import single_worker
from config.database import connect, ledger
from config.init_db import migrate_accounts
from models.accounts import Base, User, Broker, Session
from models import trading as t

ACCOUNTS = (User.__table__, Broker.__table__, Session.__table__)
DESK = [table for table in Base.metadata.sorted_tables if table not in ACCOUNTS]


def stamp(value):
    when = datetime.fromisoformat(value) if value else datetime.now(timezone.utc)
    return when if when.tzinfo else when.replace(tzinfo=timezone.utc)


def check(ok, message):
    if not ok:
        raise RuntimeError(message)


def backup_sqlite(source, folder):
    dest = folder/source.name
    with closing(sqlite3.connect(source.resolve().as_uri()+"?mode=ro",uri=True)) as src, closing(sqlite3.connect(dest)) as copy:
        src.backup(copy)
        check(copy.execute("PRAGMA integrity_check").fetchone()==("ok",),"Invalid backup")
    return dest


def load(path):
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)) as src:
        src.row_factory = sqlite3.Row
        names = [r[0] for r in src.execute("SELECT name FROM sqlite_master WHERE type='table'")]
        return {name:[dict(r) for r in src.execute('SELECT * FROM "'+name.replace('"','""')+'" ORDER BY rowid')]
                for name in names if not name.startswith("sqlite_")}


def compact(data, uid):
    check(data["ledger_owner"]==[dict(id=1,user_id=uid)],"Wrong source ledger owner")
    for rows in data.values():
        check(all(row.get("user_id",uid)==uid for row in rows),"Unexpected source owner")
    out = {table:[] for table in DESK}

    def add(table, **values):
        values.setdefault("id",uuid4().hex)
        values.setdefault("created_at",datetime.now(timezone.utc))
        values.setdefault("updated_at",values["created_at"])
        out[table].append(dict(user_id=uid,**values))
        return values["id"]

    for row in data["wallets"]:
        add(t.wallets,name=row["id"],state=json.loads(row["state"]))
    for row in data["guardian"]:
        add(t.guardian,position_ref=row["id"],state=json.loads(row["data"]))
    for name,kind in (("requests","paper"),("guardian_commands","guardian")):
        for row in data[name]:
            add(t.requests,operation=kind,request_key=row["id"])
    for row in data["audit"]:
        details=json.loads(row["payload"])
        add(t.logs,details=details,created_at=stamp(details.get("at")))
    for row in data["screens"]:
        d=json.loads(row["payload"])
        check(d.pop("id")==row["id"],"Scan identifier mismatch")
        add(t.runs,id=row["id"],status=d.pop("status"),details=d,
            created_at=stamp(d.get("started")),updated_at=stamp(d.get("finished")))
    by_key, reports = {}, {}
    for n,row in enumerate(data["screen_rows"]):
        d=json.loads(row["payload"])
        key=(row["scan"],row["symbol"])
        check(key==(d["scanId"],d["symbol"]),"Scan result mismatch")
        ref=add(t.results,scan_id=key[0],symbol=key[1],ordinal=n,metrics=metrics(d),created_at=stamp(d.get("timestamp")))
        by_key[key]=(ref,d)
        if d.get("analysis"):
            reports[d["analysis"]["id"]]=d["analysis"]
    for b in data.get("candidate_batches",[]):
        add(t.batches,id=b["batch_id"],created_at=stamp(b["created_at"]),
            details=dict(mode=b["selection_mode"],exchange=b["exchange"],horizon=b["horizon"],status=b["status"],
                         symbols=json.loads(b["submitted_symbols_json"]),rejections=json.loads(b["rejections_json"])))
    inputs={r["candidate"]:json.loads(r["payload"]) for r in data["screen_inputs"]}
    for c in data.get("stock_candidates",[]):
        original=inputs.pop(c["candidate_id"],{})
        ref,d=by_key[(original["scanId"],original["symbol"])] if original else (None,{})
        delta={k:v for k,v in original.items() if k not in d or d[k]!=v}
        instrument={k:v for k,v in c.items() if k not in ("batch_id","candidate_id","created_at")}
        add(t.candidates,id=c["candidate_id"],batch_id=c["batch_id"],result_id=ref,
            instrument=instrument,input_delta=delta,created_at=stamp(c["created_at"]))
    check(not inputs,"Unlinked analysis inputs")
    runs={r["analysis_id"]:r for r in data.get("analysis_runs",[])}
    for job in data.get("analysis_jobs",[]):
        key=job["analysis_id"]
        run=runs.pop(key)
        result=json.loads(run["result_json"] or "{}")
        summary=reports.pop(key,None)
        if summary:
            check(summary["reports"]==result["reports"] and summary["direction"]==result["direction"],
                  "Report mismatch")
        elif result:
            summary=dict(id=key,provider=run["provider"],direction=result["direction"],reports=result["reports"])
        add(t.analyses,id=key,candidate_id=run["candidate_id"],request_key=job["idempotency_key"] or key,
            status=job["status"],provider=run["provider"],configuration=json.loads(run["run_config_json"]),
            result=summary,error_message=job["failure_message"],attempts=job["attempt_count"],
            started_at=stamp(job["started_at"]) if job["started_at"] else None,
            completed_at=stamp(job["completed_at"]) if job["completed_at"] else None,
            created_at=stamp(job["created_at"]),updated_at=stamp(job["updated_at"]))
    check(not runs and not reports,"Unlinked reports")
    return out


def transfer(session, uid, data):
    tx = Transaction(session,uid)
    from sqlalchemy import union_all,literal
    existing = list(session.scalars(union_all(*[
        select(literal(table.name)).where(tx.query(table,table.c.user_id).exists()) for table in DESK])))
    check(not existing,"Target already contains trading rows. Refusing to overwrite or reimport.")
    mapped = compact(data,uid)
    profiles = {row["name"]:json.loads(row["payload"]) for row in data["screen_profiles"]}
    if profiles:
        check(not tx.state(t.preferences,"name","profiles"),"Profiles already exist")
        tx.save(t.preferences,"name","profiles",profiles)
    for table,rows in mapped.items():
        if rows:
            session.execute(table.insert().values(rows))
    for r in data["events"]:
        d = json.loads(r["payload"])
        tx.event("paper",r["id"],r["trace"],d,created_at=stamp(d.get("at")))
    for r in data["guardian_events"]:
        d = json.loads(r["data"])
        tx.event("guardian",None,r["id"],d,created_at=stamp(d.get("at")))
    totals = dict(session.execute(union_all(*[
        tx.query(table,literal(table.name),func.count()).select_from(table) for table in DESK])).all())
    for table, rows in mapped.items():
        expected = len(rows) if table is not t.events else len(data["events"])+len(data["guardian_events"])
        actual=totals[table.name]
        check(actual==expected,"Count mismatch in "+table.name)
        print(table.name,actual)
    from config.desk_migration import backfill
    backfill(session.connection())
    for table,field in ((t.wallets,"state"),(t.results,"metrics"),(t.analyses,"result"),(t.candidates,"result_id")):
        actual = dict(session.execute(tx.query(table,table.c.id,table.c[field])).all())
        check(actual=={row["id"]:row[field] for row in mapped[table]},"Content mismatch in "+table.name)


def main():
    factory=connect()
    engine=factory.kw["bind"]
    folder=ledger().parent/"backups"/datetime.now().strftime("cutover-%Y%m%d-%H%M%S")
    with single_worker(engine),single_worker(ledger()):
        folder.mkdir(parents=True)
        print("Backup:",folder.name)
        migrate_accounts(engine)
        with factory() as db:
            accounts={table.name:[dict(r) for r in db.execute(select(table)).mappings()] for table in ACCOUNTS}
        cipher=Fernet(os.environ["CREDENTIALS_KEY"].encode())
        binary=json.dumps(accounts,default=str).encode()
        archive=folder/"accounts.json.fernet"
        archive.write_bytes(cipher.encrypt(binary))
        check(cipher.decrypt(archive.read_bytes())==binary,"Account backup verification failed")
        copies={}
        for u in accounts["users"]:
            path=ledger() if u["legacy"] else ledger().with_name(u["id"]+".sqlite3")
            if path.exists():
                copies[u["id"]]=backup_sqlite(path,folder)
                activity=Path(str(path)+".activity.sqlite3")
                if activity.exists():
                    backup_sqlite(activity,folder)
        check(bool(copies),"No source data")
        migrate_accounts(engine)
        with factory.begin() as session:
            if engine.dialect.name=="postgresql":
                session.connection().exec_driver_sql("SET LOCAL idle_in_transaction_session_timeout='45s'; SELECT pg_advisory_xact_lock(745820916)")
            for uid,path in copies.items():
                transfer(session,uid,load(path))
        print("Verified and committed",len(copies),"desk(s)")


if __name__=="__main__":
    main()
