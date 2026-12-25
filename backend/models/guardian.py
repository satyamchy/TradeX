"""Guardian writes share the transaction with the associated paper fill."""
from schemas.guardian_schema import Rules

__all__ = ["read", "save", "history", "recent"]


def read(db,key):
    return db.guardian(key) or dict(version=0,settings=Rules().model_dump(mode="json"),
        sold=0,approval=None,analysis=None,high=None,status="Monitoring only")


def save(db,key,state):
    db.save_guardian(key,state)


def history(paper,key):
    with paper.transaction() as db:
        return db.history("guardian",trace=key)


def recent(paper,scope):
    with paper.transaction() as db:
        return db.cached_history(scope=scope)
