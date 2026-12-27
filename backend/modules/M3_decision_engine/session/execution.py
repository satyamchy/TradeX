"""Fill booking is independent of transport. Only reconciled quantities reach this layer."""

from decimal import Decimal as D
from uuid import uuid4
from modules.M5_position_monitoring.approvals import validate_sale, sale_terms
from models import trading_session as repo
from modules.M3_decision_engine.decision import paper_research
from modules.M4_execution import paper_fill
from utils.nse_session import now_ist


def position(intent, day):
    return dict(
        journey_id=intent["journey_id"],
        purchase_reason=intent.get("reason"),
        assessment=intent.get("assessment"),
        symbol=intent["symbol"],
        day=day,
        entry=intent["fill"],
        quantity=intent["quantity"],
        distance=intent["distance"],
        stop=intent["stop"],
        target=intent["target"],
        mark=intent["fill"],
        unrealized="0",
    )


def book(db, state, intent, amount):
    intent["fill"] = str(amount)
    repo.order(db, state, intent, "FILLED")
    state["working"] = None
    key = intent["journey_id"]
    qty = intent["quantity"]
    daily = state["daily"]
    stats = state["stats"]
    if intent["side"] == "BUY":
        state["position"] = position(intent, daily["day"])
        daily["count"] += 1
        stats["bought"] += 1
        repo.journal(
            db,
            state,
            key,
            "Execution",
            f"Bought {qty} {intent['symbol']} at {amount}",
            order_id=intent["id"],
            values={"entry": amount},
            fill=intent,
        )
        repo.journal(db, state, key, "Monitoring", "Position Guardian active")
        return
    pos = state["position"]
    terms = sale_terms(pos["entry"], qty, amount)
    net = D(terms["net"])
    daily["net"] = str(D(daily["net"]) + net)
    stats["net"] = str(D(stats["net"]) + net)
    stats["fees"] = str(D(stats["fees"]) + D(terms["fees"]))
    total = D(pos.get("realized", "0")) + net
    if qty < pos["quantity"]:
        pos.update(quantity=pos["quantity"] - qty, realized=str(total))
        state.update(status="Paused", force=None)
        repo.journal(
            db,
            state,
            key,
            "Monitoring",
            "Partial exit. Review remaining exposure.",
            order_id=intent["id"],
            fill=intent,
            terms=terms,
            values={"pnl": total},
        )
        return
    stats["closed"] += 1
    stats["wins"] += int(total > 0)
    state["equity"].append(dict(time=state["bar"], net=stats["net"]))
    repo.closed(db, dict(pos, exit=str(amount), pnl=str(total)))
    state.update(position=None, force=None)
    repo.journal(
        db,
        state,
        key,
        "Exit",
        intent["reason"],
        order_id=intent["id"],
        values={"exit": amount, "pnl": total},
        fill=intent,
        terms=terms,
    )
    repo.journal(
        db,
        state,
        key,
        "Feedback",
        f"Net {total} after estimated fees",
        outcome="Win" if total > 0 else "Loss" if total < 0 else "Flat",
        strategy=state["config"]["strategy"],
    )


def submit(db, state, intent, approved=False):
    side = intent["side"]
    key = intent["journey_id"]
    reason = repo.check_controls(db, state, side)
    if not reason and side=="BUY" and state["config"]["mode"]=="PAPER":
        current, reason = paper_research(db,state,intent["symbol"],now_ist())
        if not reason and current!=intent.get("assessment"):
            reason = "Research changed since risk evaluation"
    if reason:
        repo.journal(db, state, key, "Risk", reason, decision="BLOCK")
        return
    if state["working"] or (side == "BUY") == bool(state["position"]):
        raise ValueError("Order or exposure changed")
    if side == "SELL":
        pos = state["position"]
        validate_sale(
            pos["entry"],
            pos["quantity"],
            intent["quantity"],
            D(intent["limit"]),
            D(pos["mark"]),
            intent if approved else None,
        )
    if side == "BUY" and not state["demo"]:
        claim = ":".join((state["config"]["mode"], intent["symbol"], str(state["bar"])))
        if not db.claim("command-entry", claim):
            repo.journal(db, state, key, "Risk", "Entry already attempted on this bar", decision="BLOCK")
            return
    if not db.claim("command-" + side, key + ":" + str(state["bar"])):
        raise ValueError("Duplicate order")
    intent = dict(intent, id=uuid4().hex[:24], bar=state["bar"], approved=approved)
    if state["config"]["mode"] == "PAPER":
        if side=="SELL" and state["position"].get("assessment"):
            intent = dict(intent,assessment=state["position"]["assessment"])
        book(db, state, intent, paper_fill.command_fill(intent))
    else:
        state["working"] = intent
        repo.order(db, state, intent, "RESERVED")
        repo.journal(db, state, key, "Execution", "Limit order reserved", client_id=intent["id"])
