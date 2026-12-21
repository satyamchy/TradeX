"""Guardian writes share the transaction with the associated paper fill."""
from app.trading.nse_session import now_ist
from .schemas import Rules


def read(db,key):
    return db.guardian(key) or dict(version=0,settings=Rules().model_dump(mode="json"),
        sold=0,approval=None,analysis=None,high=None,status="Monitoring only")


def save(db,key,state):
    db.save_guardian(key,state)


def record(db,row,action,**details):
    key = row["id"]
    event = dict(module="M5",at=now_ist().isoformat(timespec="seconds"),trace=key,
                 symbol=row["symbol"],action=action,**details)
    db.event("guardian",None,key,event)
    db.log({k:v for k,v in event.items() if k not in ("report","settings")})


def history(paper,key):
    with paper.transaction() as db:
        return db.history("guardian",trace=key)


def recent(paper,scope):
    with paper.transaction() as db:
        return db.cached_history(scope=scope)
