"""A committed correlation ID precedes each single IOC submission. Never resend unknowns."""

from decimal import Decimal as D
import os
from app.shared.config import settings
from app.trading.nse_session import (
    now_ist,
    is_nse_cash_session_open,
    is_past_entry_cutoff,
    new_entries_blocked,
)
from . import session_repository as repo
from .execution_service import book

CONSENT = "AUTHORIZE DHAN LIVE"


def ready(broker, cfg, intent=None):
    if not settings.live_execution_allowed or os.getenv("DHAN_LIVE_READY") != "true":
        raise ValueError("Live routing disabled by deployment settings")
    if getattr(broker, "session", None):
        broker.credentials(trading=True)
    if not broker.sdk or not is_nse_cash_session_open():
        raise ValueError("Connected Dhan account and open market required")
    buying = not intent or intent["side"] == "BUY"
    if buying and (is_past_entry_cutoff() or new_entries_blocked()):
        raise ValueError("New entries closed")
    account = broker.account()
    if account.get("verified") is not True:
        raise ValueError("Dhan account verification failed")
    if account.get("status") != "Connected" or any(
        not isinstance(account.get(k), list) for k in ("Orders", "Positions", "Holdings", "Trades")
    ):
        raise ValueError("Complete broker reconciliation required")
    if buying and D(str(account.get("available") or 0)) < D(cfg["allocation"]):
        raise ValueError("Insufficient available funds")
    if any(
        o.get("orderStatus") not in ("TRADED", "REJECTED", "CANCELLED", "EXPIRED")
        for o in account["Orders"]
    ):
        raise ValueError("Unresolved Dhan orders")
    ids = {s: str(broker.resolve(s)) for s in cfg["watchlist"]}
    if not all(s.isdigit() and int(s) > 0 for s in ids.values()) or len(set(ids.values())) != len(ids):
        raise ValueError("Overlapping instrument mappings")
    if buying:
        realized = sum(D(str(p["realizedProfit"])) for p in account["Positions"])
        if realized - D(intent["risk"] if intent else 0) <= -D(cfg["dailyLimit"]):
            raise ValueError("Dhan daily loss limit")
    positions = [p for p in account["Positions"] if int(p["netQty"])]
    if buying and positions:
        raise ValueError("Existing broker exposure")
    if not buying:
        if (
            len(positions) != 1
            or str(positions[0]["securityId"]) != ids[intent["symbol"]]
            or positions[0]["productType"] != "INTRADAY"
            or positions[0]["exchangeSegment"] != "NSE_EQ"
            or int(positions[0]["netQty"]) != intent["quantity"]
        ):
            raise ValueError("Reconcile open position on Dhan")
    return ids


def reconcile(desk, intent):
    broker = desk.market.broker
    result = broker.read("get_order_by_correlationID", intent["id"])
    if isinstance(result, list):
        if len(result) != 1:
            return
        result = result[0]
    if (
        not result.get("orderId")
        or result.get("correlationId") != intent["id"]
        or result.get("transactionType") != intent["side"]
        or str(result.get("securityId")) != intent["security_id"]
        or int(result["quantity"]) != intent["quantity"]
    ):
        return
    status = result.get("orderStatus")
    with desk.paper.transaction() as db:
        state = repo.current(db)
        if (state["working"] or {}).get("id") != intent["id"]:
            return
        intent["broker_id"] = str(result["orderId"])
        qty = int(result["filledQty"])
        key = intent["journey_id"]
        if status in ("TRADED", "CANCELLED", "EXPIRED") and 0 < qty <= intent["quantity"]:
            amount = D(str(result["averageTradedPrice"]))
            if amount <= 0 or (
                amount > D(intent["limit"]) if intent["side"] == "BUY" else amount < D(intent["limit"])
            ):
                raise ValueError("Unexpected broker fill")
            intent["quantity"] = qty
            book(db, state, intent, amount)
        elif status in ("REJECTED", "CANCELLED", "EXPIRED") and not qty:
            repo.order(db, state, intent, status)
            repo.journal(db, state, key, "Execution", status, order_id=intent["id"], decision="BLOCK")
            state.update(working=None, status="Paused", force=None)
        else:
            return
        repo.save(db, state)


def dispatch(desk, state):
    intent = state["working"]
    if intent.get("sent"):
        return reconcile(desk, intent)
    broker = desk.market.broker
    try:
        ids = ready(broker, state["config"], intent)
        from app.dhan.auth import Account
        from app.dhan.service import budget
        if isinstance(broker.session, Account):
            budget(broker.session.client).reserve("placeOrder")
        failure = None
    except Exception:
        failure = "Dhan readiness failed"
    with desk.paper.transaction() as db:
        current = repo.current(db)
        working = current["working"] or {}
        if working.get("id") != intent["id"] or working.get("sent"):
            return
        failure = failure or repo.check_controls(db, current, intent["side"])
        if (
            intent["side"] == "BUY"
            and not intent.get("approved")
            and db.wallet("NSE").get("requireApproval", True)
        ):
            failure = "Wallet approval policy changed"
        if intent["side"] == "BUY" and current["status"] != "Running":
            failure = "Entries stopped"
        if (
            current["authorized"] != str(now_ist().date())
            or not 0 <= now_ist().timestamp() - intent["bar"] - 300 < 105
        ):
            failure = "Authorization or quote expired"
        if failure:
            current.update(working=None, force=None)
            if current["status"] == "Running":
                current["status"] = "Paused"
            repo.order(db, current, intent, "BLOCK")
            repo.journal(db, current, intent["journey_id"], "Execution", failure, decision="BLOCK")
            repo.save(db, current)
            return
        intent.update(sent=True, security_id=ids[intent["symbol"]])
        current["working"] = intent
        repo.order(db, current, intent, "RECONCILING")
        repo.note(current, "Execution", "Awaiting Dhan confirmation. Verify exposure on Dhan.")
        repo.save(db, current)
    # An ambiguous network result is recovered by correlation ID on subsequent cycles.
    broker.sdk.place_order(
        security_id=intent["security_id"],
        exchange_segment="NSE_EQ",
        transaction_type=intent["side"],
        quantity=intent["quantity"],
        order_type="LIMIT",
        product_type="INTRADAY",
        price=float(intent["limit"]),
        validity="IOC",
        tag=intent["id"],
    )
    reconcile(desk, intent)
