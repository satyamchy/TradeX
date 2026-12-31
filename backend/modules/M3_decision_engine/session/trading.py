"""Serialize commands and fills in the ledger. Market reads run outside its lock."""

from decimal import Decimal as D
import logging
from uuid import uuid4
from utils.nse_session import ist
from utils.nse_session import now_ist, is_nse_cash_session_open
from models import trading as t
from modules.M1_stock_selection import factors as discovery_service
from modules.M3_decision_engine.session import evaluation as analysis_service, live as live_service
from models import trading_session as repo
from modules.M3_decision_engine.session.execution import submit
from modules.M3_decision_engine.decision import paper_research
from models.journey import record_decision, history
from modules.M5_position_monitoring.session_monitor import monitor
from modules.M6_activity.reports import paper_session_report

log = logging.getLogger(__name__)


def empty_day(day=""):
    return dict(day=day, count=0, net="0")


def fresh(state):
    return state["demo"] or (
        is_nse_cash_session_open() and 0 <= now_ist().timestamp() - state["bar"] - 300 < 105
    )


def dhan_ready(desk):
    auth = desk.auth
    return bool(auth and not getattr(auth, "blocked", False) and not getattr(auth, "closed", False)
                and auth.status()["status"] == "Active")


def start(db, cfg, *, autopilot=False):
    demo = cfg["watchlist"] == ["DEMO"]
    if demo:
        from datetime import timedelta

        cfg["replayEnd"] = str(now_ist().date() - timedelta(days=1))
    daily = None if demo else db.state(t.preferences, "name", "daily_" + cfg["mode"])
    state = dict(
        id=uuid4().hex,
        config=cfg,
        status="Running",
        demo=demo,
        bar=0,
        position=None,
        force=None,
        authorized=str(now_ist().date()) if cfg["mode"] == "LIVE" else None,
        stats=dict(discovered=0, blocked=0, waiting=0, bought=0, closed=0, wins=0, net="0", fees="0"),
        daily=daily or empty_day(),
        pending=None,
        working=None,
        log=[],
        orders=[],
        equity=[],
        latest=[],
    )
    if autopilot:
        state["autopilot"] = dict(status="Scheduled", detail="Checking readiness", heartbeat=None)
    reason = repo.check_controls(db, state, "BUY")
    if reason:
        raise ValueError(reason)
    repo.note(state, "Session", cfg["mode"] + " session started")
    repo.audit(db, state, "Enabled", "User enabled scheduled paper trading", config=cfg)
    repo.save(db, state, new=True)
    return state


def propose(db, state, intent):
    cfg = state["config"]
    review = cfg["execution"] == "Manual"
    if intent["side"] == "BUY":
        wallet = db.wallet("DEMO" if state["demo"] else "NSE") or {}
        review = review or cfg["requireApproval"] or wallet.get("requireApproval", True)
    else:
        review = review or D(intent["net"]) < 0
    key = intent["journey_id"]
    repo.audit(db, state, "Paper intent", intent["reason"], symbol=intent["symbol"], journey=key,
               side=intent["side"], units=intent["quantity"], limit=intent["limit"],
               approvalRequired=review, execution="Simulated")
    if review:
        state["pending"] = dict(intent, approval=str(uuid4()), bar=state["bar"])
        repo.journal(db, state, key, "Approval", intent["side"] + " approval required", terms=intent)
    else:
        repo.journal(db, state, key, "Approval", "Automatic policy allowed " + intent["side"], terms=intent)
        submit(db, state, intent)


def cancel(db, state, reason):
    pending = state["pending"]
    repo.journal(
        db,
        state,
        pending["journey_id"],
        "Approval",
        reason,
        decision="BLOCK" if pending["side"] == "BUY" else None,
    )
    state.update(pending=None, force=None)
    if state.get("autopilot") and state["status"] == "Emergency" and state["position"]:
        state["force"] = "Emergency exit"


def control(desk, cmd):
    scheduled = cmd.action == "Autopilot"
    if cmd.action in ("Start", "Autopilot"):
        if not cmd.config:
            raise ValueError("Session settings required")
        cfg = cmd.config.model_dump(mode="json")
        if scheduled and (cfg["mode"] != "PAPER" or "DEMO" in cfg["watchlist"]
                          or cfg["execution"] != "Automatic" or cmd.authorization):
            raise ValueError("Autopilot requires Automatic PAPER and an NSE watchlist")
        if cfg["mode"] == "LIVE":
            if cmd.authorization != live_service.CONSENT:
                raise ValueError("Explicit authorization required")
            live_service.ready(desk.market.broker, cfg)
    with desk.paper.transaction() as db:
        state = repo.current(db)
        if not db.claim("command-control", cmd.key):
            return state
        if cmd.action in ("Start", "Autopilot"):
            if state and (
                state["status"] not in ("Stopped", "Emergency") or state["position"] or state["working"]
            ):
                raise ValueError("Stop and reconcile the existing session first")
            if state and state.get("autopilot"):
                paper_session_report(db, state)
                repo.save(db, state)
            return start(db, cfg, autopilot=scheduled)
        if not state or cmd.session_id != state["id"]:
            raise ValueError("Session changed. Refresh before proceeding")
        action = cmd.action
        repo.audit(db, state, "Control", "User requested " + action)
        pending = state["pending"]
        if action in ("Approve", "Reject"):
            if not pending or str(cmd.approval) != pending["approval"]:
                raise ValueError("Approval changed or already used")
            if action == "Approve" and state.get("autopilot"):
                from utils.nse_session import is_past_entry_cutoff
                yahoo_paper = (state["config"]["mode"] == "PAPER" and state["autopilot"].get("source") == "Yahoo Finance")
                if not yahoo_paper and not dhan_ready(desk):
                    raise ValueError("Reconnect Dhan before approving")
                if pending["side"] == "BUY" and (is_past_entry_cutoff() or state["status"] != "Running"):
                    raise ValueError("Entry window closed")
            if action == "Reject" or not fresh(state):
                cancel(db, state, "Rejected by user" if action == "Reject" else "Quote expired")
            else:
                state["pending"] = None
                repo.journal(
                    db, state, pending["journey_id"], "Approval", "Approved by user", terms=pending
                )
                submit(db, state, pending, approved=True)
            if state.get("autopilot"):
                state["autopilot"].update(status="Monitoring" if state["position"] else state["status"],
                                          detail=state["message"])
        elif action == "Exit":
            if not state["position"] or state["working"] or pending:
                raise ValueError("No available position")
            state["force"] = "Manual exit"
        else:
            if action == "Resume" and state["status"] != "Paused":
                raise ValueError("Only paused sessions can resume")
            if action == "Pause" and state["status"] != "Running":
                raise ValueError("Session is not running")
            if state.get("autopilot") and state["status"] == "Emergency" and action != "Emergency":
                raise ValueError("Emergency stop is latched. Start a new session after reconciliation")
            if pending and pending["side"] == "BUY":
                cancel(db, state, "Entry cancelled")
            state["status"] = {
                "Pause": "Paused",
                "Resume": "Running",
                "Stop": "Stopped",
                "Emergency": "Emergency",
            }[action]
            if action == "Emergency":
                state["force"] = "Emergency exit"
            if state.get("autopilot"):
                state["autopilot"].update(status=state["status"], detail="Monitoring open position" if state["position"] else state["status"])
            repo.note(state, "Session", state["status"])
        repo.save(db, state)
        return state


def discover(db, state, universe):
    cfg, stats = state["config"], state["stats"]
    cash = D(cfg["capital"]) + D(stats["net"])
    breadth = discovery_service.breadth(universe)
    multiplier = (db.state(t.preferences, "name", "atr") or {}).get(cfg["strategy"], 1)
    results = []
    for symbol, bars in universe.items():
        try:
            research, block = paper_research(db,state,symbol,now_ist())
            if block:
                result = dict(decision="BLOCK",reason=block,score=0,points={},response={},terms=None)
            else:
                result = analysis_service.evaluate(symbol, bars, cfg, state["daily"], breadth, cash, multiplier)
            if research:
                result["response"]["assessment"] = research
        except (KeyError, ValueError, ArithmeticError):
            repo.audit(db, state, "Strategy error", "Incomplete indicator history", symbol=symbol, outcome="error")
            result = dict(
                decision="BLOCK",
                reason="Incomplete indicator history",
                score=0,
                points={},
                response={},
                terms=None,
            )
        results.append(dict(result, symbol=symbol))
    results.sort(key=lambda r: r["score"], reverse=True)
    state["latest"] = []
    candidate = None
    for rank, r in enumerate(results, 1):
        symbol = r["symbol"]
        if r["decision"] == "BUY" and candidate:
            r.update(decision="BLOCK", reason="Higher ranked opportunity selected")
        decision = r["decision"]
        key = record_decision(db, state, r)
        evidence = r["response"]
        repo.audit(db, state, "Selection", r["reason"], symbol=symbol, decision=decision,
                   rank=rank, score=r["score"], threshold=cfg["minScore"], factors=r["points"],
                   close=universe[symbol][-1]["close"], signal=evidence.get("signal", {}).get("side"),
                   direction=evidence.get("direction"), journey=key)
        assessment = r["response"].get("assessment")
        if assessment:
            db.event("decision",None,assessment["correlation_id"],dict(module="M3",symbol=symbol,
                action=decision,reason=r["reason"],journey_id=key,analysis_id=assessment["analysis_id"]))
        stats["discovered"] += 1
        stats["blocked"] += int(decision == "BLOCK")
        stats["waiting"] += int(decision == "WAIT")
        state["latest"].append(
            dict(journey_id=key, **{k: r[k] for k in ("symbol", "score", "decision", "reason", "points")})
        )
        if decision == "BUY":
            candidate = dict(r["terms"], journey_id=key, symbol=symbol, side="BUY", reason=r["reason"])
            if assessment:
                candidate["assessment"] = assessment
    repo.note(state, "Analysis", f"Scored {len(results)} symbols")
    if candidate:
        propose(db, state, candidate)


def advance(db, state, universe):
    pos = state["position"]
    bars = next(iter(universe.values()))
    bar = bars[-1]["time"]
    if bar < state["bar"] or (bar == state["bar"] and not state["force"]):
        return
    state["bar"] = bar
    if not fresh(state):
        state["message"] = "Waiting for fresh completed bars"
        return
    state["charts"] = {
        symbol: [
            {k: b[k] for k in ("time", "open", "close", "high", "low", "volume", "fast", "slow")}
            for b in series[-75:]
        ]
        for symbol, series in universe.items()
    }
    day = str(ist(bar).date())
    if state["daily"]["day"] != day:
        state["daily"] = empty_day(day)
    if pos:
        intent = monitor(pos, universe[pos["symbol"]][-1], state["config"], state["daily"], state["force"])
        repo.journal(
            db,
            state,
            pos["journey_id"],
            "Monitoring",
            f"Mark {pos['mark']} · stop {pos['stop']}",
            bar=bar,
            unrealized=pos["unrealized"],
        )
        state["force"] = None
        if intent:
            propose(db, state, intent)
    elif state["status"] == "Running":
        reason = repo.check_controls(db, state, "BUY")
        if reason:
            repo.audit(db, state, "Risk", reason)
            repo.note(state, "Risk", reason)
        else:
            discover(db, state, universe)


def snapshot(desk):
    with desk.paper.transaction() as db:
        return repo.current(db)


def journeys(desk, **params):
    with desk.paper.transaction() as db:
        return history(db, **params)


def sessions(desk, offset):
    from modules.M6_activity.analytics import performance

    with desk.paper.transaction() as db:
        records = repo.summaries(db, offset)
    rows = []
    for key, created, cfg, stats, equity, status in records[:20]:
        prior = D(0)
        trades = []
        for point in equity:
            total = D(point["net"])
            trades.append(dict(pnl=total - prior, strategy=cfg["strategy"]))
            prior = total
        rows.append(
            dict(
                id=key,
                created=created,
                config=cfg,
                stats=stats,
                equity=equity,
                status=status,
                evaluation=performance(trades),
            )
        )
    return dict(rows=rows, more=len(records) > 20)


def cycle(desk):
    old = snapshot(desk)
    if not old:
        return
    if old.get("autopilot"):
        raise ValueError("Scheduled sessions advance automatically")
    if old["working"]:
        live_service.dispatch(desk, old)
        return
    if old["pending"] and fresh(old):
        return
    if not old["position"] and old["status"] != "Running":
        return
    if not old["demo"] and not is_nse_cash_session_open():
        return
    if not old["demo"] and old["bar"] and not old["force"] and not old["pending"]:
        if now_ist().timestamp() < old["bar"] + 600:
            return
    cfg = old["config"]
    if old["position"]:
        cfg = dict(cfg, watchlist=[old["position"]["symbol"]])
    universe = discovery_service.load(desk, cfg)
    if old["demo"]:
        bars = universe["DEMO"]
        index = next(
            (
                i
                for i, b in enumerate(bars)
                if i >= 300 and (b["time"] > old["bar"] or (b["time"] == old["bar"] and old["force"]))
            ),
            None,
        )
        universe = {"DEMO": bars[: index + 1]} if index is not None else {}
    if len({v[-1]["time"] for v in universe.values()}) > 1:
        raise ValueError("Asynchronous watchlist data")
    with desk.paper.transaction() as db:
        state = repo.current(db)
        if state != old:
            return
        if state["pending"]:
            emergency = state["status"] == "Emergency"
            cancel(db, state, "Quote expired")
            if emergency:
                state["force"] = "Emergency exit"
        if state["authorized"] and state["authorized"] != str(now_ist().date()):
            state.update(
                status="Stopped", message="Authorization expired. Reconcile exposure directly on Dhan."
            )
        elif not universe:
            state.update(status="Stopped", message="Replay complete")
        else:
            advance(db, state, universe)
        repo.save(db, state)


def unavailable(desk):
    with desk.paper.transaction() as db:
        state = repo.current(db)
        if state:
            state["message"] = (
                "Order unresolved. Check Dhan. No resubmission."
                if state["working"]
                else "Cycle unavailable. Check market data and server log."
            )
            repo.save(db, state)
