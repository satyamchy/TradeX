"""SQLite state and event writes share the dashboard's immediate transaction."""
import json
from app.trading.nse_session import now_ist
from modules.M6_activity.events import emit,scope,STANDALONE_OWNER
from uuid import uuid5,NAMESPACE_URL
from .schemas import Rules


def setup(paper):
    with paper.transaction() as db:
        db.execute("CREATE TABLE IF NOT EXISTS guardian (id TEXT PRIMARY KEY, data TEXT)")
        db.execute("CREATE TABLE IF NOT EXISTS guardian_events (id TEXT, data TEXT)")
        db.execute("CREATE INDEX IF NOT EXISTS guardian_trace ON guardian_events(id)")
        db.execute("CREATE TABLE IF NOT EXISTS guardian_commands (id TEXT PRIMARY KEY)")


def read(db,key):
    row = db.execute("SELECT data FROM guardian WHERE id=?",(key,)).fetchone()
    return json.loads(row[0]) if row else dict(version=0,settings=Rules().model_dump(mode="json"),
        sold=0,approval=None,analysis=None,high=None,status="Monitoring only")


def save(db,key,state):
    db.execute("INSERT OR REPLACE INTO guardian VALUES (?,?)",(key,json.dumps(state)))


def record(db,row,action,**details):
    key = row["id"]
    event = dict(module="M5",at=now_ist().isoformat(timespec="seconds"),trace=key,
                 symbol=row["symbol"],action=action,**details)
    db.execute("INSERT INTO guardian_events VALUES (?,?)",(key,json.dumps(event)))
    safe = {k:v for k,v in event.items() if k not in ("report","settings")}
    db.execute("INSERT INTO audit VALUES (?)",(json.dumps(safe),))
    with scope(owner=STANDALONE_OWNER,correlation=uuid5(NAMESPACE_URL,key),symbol=row["symbol"]):
        emit("M5",action,outputs=safe)


def history(paper,key):
    with paper.transaction() as db:
        return [json.loads(r[0]) for r in db.execute(
            "SELECT data FROM guardian_events WHERE id=? ORDER BY rowid DESC LIMIT 100",(key,))]


def recent(paper,scope):
    """Keep closed positions discoverable without rebroadcasting research reports."""
    with paper.transaction() as db:
        rows = db.execute("""SELECT data FROM guardian_events
            WHERE (id LIKE ? OR instr(id,':')=0)
            AND json_extract(data,'$.action') IN ('Paper LIMIT filled','Broker sell update','Broker exposure closed')
            ORDER BY rowid DESC LIMIT 8""",(scope+":%",))
        return [json.loads(row[0]) for row in rows]
