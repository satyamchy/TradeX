"""Project existing wallet actions into the unified history in the fill transaction."""

from decimal import Decimal
from uuid import uuid4
from sqlalchemy import or_
from models import trading as t
from .journey_repository import append, discovery, j


def scanner_key(db, source, symbol):
    if source:
        row = db.conn.execute(
            db.query(j)
            .where(j.c.symbol == symbol, or_(j.c.session_id == source, j.c.journey_id == source))
            .join(t.sessions, t.sessions.c.id == j.c.session_id)
            .where(t.sessions.c.kind == "SCAN")
        ).first()
        if row:
            return row.journey_id


def research(db, source, row):
    key = scanner_key(db, source, row.get("symbol"))
    if key:
        append(
            db,
            key,
            "Analysis",
            row.get("action") or "Research",
            response=row.get("output"),
            status=row.get("status"),
        )


def begin(db, name, symbol, source=None):
    key = scanner_key(db, source, symbol)
    if key:
        row = db.conn.execute(db.query(j).where(j.c.journey_id == key)).one()
        if row.entry is None and row.stage in ("Discovery", "Analysis"):
            return key
    session = uuid4().hex
    db.add(t.sessions, id=session, kind="WALLET", state=dict(wallet=name))
    row = discovery(db.uid, session, symbol, "Wallet opportunity", source=source)
    db.conn.execute(j.insert().values(**row))
    return row["journey_id"]


def record(db, key, row, pos):
    text = row["action"]
    if "FILLED" in text or text == "Guardian paper LIMIT filled":
        exiting = "pnl" in row
        oid = uuid4().hex
        row["desk_order_id"] = oid
        db.add(t.orders, id=oid, journey_id=key, status="FILLED", details=row)
        if exiting:
            prior = db.conn.scalar(db.query(j, j.c.pnl).where(j.c.journey_id == key))
            total = Decimal(row["pnl"]) + (prior or 0)
            db.save(t.positions, "journey_id", key, pos or dict(closed=True, pnl=str(total)))
            append(
                db, key, "Exit", text, order_id=oid, values={"exit": row["price"], "pnl": total}, fill=row
            )
            append(db, key, "Monitoring" if pos else "Feedback", f"Realized {total}")
        else:
            db.save(t.positions, "journey_id", key, pos)
            append(
                db,
                key,
                "Execution",
                text,
                order_id=oid,
                decision="BUY" if pos["side"] == "BUY" else "SELL",
                values={"entry": row["price"]},
                fill=row,
            )
            append(db, key, "Monitoring", "Wallet monitoring started")
    else:
        blocked = text.startswith("REJECTED") or text in ("Entry rejected", "Entry cancelled")
        stage = (
            "Analysis"
            if row["module"] == "M3"
            else "Approval"
            if "approv" in text.lower()
            else "Risk"
            if row["module"] == "M4"
            else "Monitoring"
        )
        append(db, key, stage, text, decision="BLOCK" if blocked else None, response=row)
