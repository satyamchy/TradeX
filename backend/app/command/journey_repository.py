"""All writes run in the caller's user-scoped ledger transaction."""

from uuid import uuid4
from sqlalchemy import func
from app.trading.nse_session import now_ist
from models import trading as t

j = t.stock_journeys


def event(stage, reason, at=None, **data):
    return dict(stage=stage, at=at or now_ist().isoformat(), reason=reason, **data)


def discovery(uid, session, symbol, reason, *, key=None, score=None, decision="WAIT", at=None, **data):
    return dict(
        user_id=uid,
        journey_id=key or uuid4().hex,
        session_id=session,
        stock_id="NSE:" + symbol if symbol != "DEMO" else "SIM:DEMO",
        symbol=symbol,
        stage="Discovery",
        decision=decision,
        score=score,
        reason=reason,
        events=[event("Discovery", reason, at, score=score, decision=decision, **data)],
    )


def scanned(uid, session, key, symbol, metrics, at=None):
    return discovery(
        uid,
        session,
        symbol,
        metrics.get("reason") or "Screened",
        key=key,
        score=metrics.get("score"),
        at=at,
        decision="WAIT" if metrics.get("selected") else "BLOCK",
        conditions=metrics.get("conditions"),
        provider=metrics.get("provider"),
    )


def append(db, key, stage, reason, *, decision=None, order_id=None, values=None, **data):
    where = (j.c.user_id == db.uid) & (j.c.journey_id == key)
    row = db.conn.execute(db.query(j).where(where).with_for_update()).one()
    changes = dict(values or {})
    if order_id:
        changes["order_ids"] = [*row.order_ids, order_id]
    changes.update(
        stage=stage,
        reason=reason,
        decision=decision or row.decision,
        events=[
            *row.events,
            event(stage, reason, decision=decision or row.decision, order_id=order_id, **data),
        ],
    )
    db.conn.execute(j.update().where(where).values(**changes))


def history(db, search="", decision="", session="", offset=0):
    q = db.query(j)
    if session:
        q = q.where(j.c.session_id == session)
    if decision:
        q = q.where(j.c.decision == decision)
    if search:
        from sqlalchemy import or_

        q = q.where(
            or_(
                *(
                    field.icontains(search, autoescape=True)
                    for field in (j.c.symbol, j.c.stock_id, j.c.journey_id, j.c.session_id, j.c.reason)
                )
            )
        )
    count = db.conn.scalar(q.with_only_columns(func.count()).select_from(j))
    rows = db.conn.execute(
        q.order_by(j.c.created_at.desc(), j.c.journey_id.desc()).offset(offset).limit(30)
    )
    return {"total": count, "rows": [dict(r) for r in rows.mappings()]}


def record_decision(db, state, r):
    symbol, decision = r["symbol"], r["decision"]
    row = discovery(
        db.uid,
        state["id"],
        symbol,
        "Completed five-minute bar",
        score=r["score"],
        bar=state["bar"],
        points=r["points"],
    )
    key = row["journey_id"]
    row.update(stage="Risk", decision=decision, reason=r["reason"])
    row["events"].extend(
        [
            event("Analysis", "Local technical report", response=r["response"]),
            event("Risk", r["reason"], terms=r["terms"], decision=decision),
        ]
    )
    db.conn.execute(t.stock_journeys.insert().values(**row))
    return key
