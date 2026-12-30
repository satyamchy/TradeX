"""One recurring NSE paper session per opted-in desk, under the desk worker lease."""

import asyncio
import logging
from datetime import time, timedelta

from models import trading_session as repo
from modules.M1_stock_selection import factors, nse_public
from modules.M3_decision_engine.session import trading
from modules.M6_activity.reports import paper_session_report
from utils.nse_session import is_nse_cash_session_open, is_past_entry_cutoff, now_ist

log = logging.getLogger(__name__)


def eligible(state):
    return bool(
        state
        and state.get("autopilot")
        and not state["demo"]
        and state["config"]["mode"] == "PAPER"
        and not state["working"]
        and not state["authorized"]
        and "DEMO" not in state["config"]["watchlist"]
        and (state["status"] == "Running" or state["position"])
    )


def readiness(db, desk, state):
    reason = repo.check_controls(db, state, "SELL" if state["position"] else "BUY")
    if reason:
        return reason
    if not trading.dhan_ready(desk):
        return "Reconnect Dhan in Settings with an active token"


def mark(db, state, now, status, detail, **fields):
    agent = state["autopilot"]
    agent.update(status=status, detail=detail, heartbeat=now.isoformat(timespec="minutes"), **fields)
    repo.save(db, state)


def prepare(desk, calendar, now):
    with desk.paper.transaction() as db:
        state = repo.current(db)
        if not state or not state.get("autopilot") or state["config"]["mode"] != "PAPER":
            return
        agent = state["autopilot"]
        day = str(now.date())
        previous = agent.get("sessionDay")
        if previous and (previous < day or now.time() >= time(15, 45)):
            paper_session_report(db, state)
            repo.save(db, state)
        if (now.weekday() < 5 and time(9, 15) <= now.time() <= time(15, 30)
                and eligible(state) and day not in (calendar or ())):
            agent["sessionDay"] = day
        if not eligible(state):
            return
        if state["pending"] and not trading.fresh(state):
            trading.cancel(db, state, "Quote expired")
        reason = readiness(db, desk, state)
        if reason:
            return mark(db, state, now, "Blocked", reason)
        if now.weekday() >= 5 or now.time() < time(8, 45):
            return mark(db, state, now, "Scheduled", "Preflight at 08:45 IST on trading days")
        if now.time() > time(15, 30):
            return mark(
                db,
                state,
                now,
                "Finished",
                "Open position needs attention"
                if state["position"]
                else "Market closed · next start at 09:15 IST on a trading day",
            )
        if calendar is None and now.time() >= time(9):
            return "calendar"
        if calendar is not None and day in calendar:
            return mark(db, state, now, "Scheduled", "NSE holiday · waiting for next trading day")
        if not is_nse_cash_session_open(now):
            return mark(db, state, now, "Scheduled", "Dhan ready · waiting for 09:15 IST")
        if not state["position"] and not any(d.startswith(str(now.year) + "-") for d in calendar or ()):
            return mark(db, state, now, "Blocked", "NSE calendar unavailable · retrying")
        if state["pending"]:
            return mark(db, state, now, "Awaiting approval", state["message"])
        if not state["position"] and is_past_entry_cutoff(now):
            return mark(db, state, now, "Finished", "Entry window closed · report at 15:45 IST")
        if now.time() < time(9, 20):
            if agent.get("prepared") != day:
                mark(db, state, now, "Scanning", "Checking Dhan watchlist history")
                return state
            return mark(db, state, now, "Scheduled", "Waiting for first completed candle at 09:20 IST")
        slot = int(now.timestamp()) // 300 * 300
        if not state["force"] and (state["bar"] >= slot - 300 or now.timestamp() - slot >= 105):
            detail = "Next candle " + (now + timedelta(seconds=slot + 300 - now.timestamp())).strftime(
                "%H:%M IST"
            )
            if agent["status"] == "Blocked":
                detail = agent["detail"]
            status = (
                agent["status"]
                if agent["status"] == "Blocked"
                else "Monitoring"
                if state["position"]
                else "Scheduled"
            )
            return mark(db, state, now, status, detail)
        mark(db, state, now, "Monitoring" if state["position"] else "Scanning", "Reading Dhan candles")
        return state


def execute(desk, old):
    cfg = old["config"]
    if old["position"]:
        cfg = dict(cfg, watchlist=[old["position"]["symbol"]])
    try:
        universe = factors.load(desk, cfg, strict=True)
        stamps = {bars[-1]["time"] for bars in universe.values()}
        if len(stamps) != 1 or set(universe) != set(cfg["watchlist"]):
            raise ValueError("Incomplete candles")
    except (OSError, ValueError, LookupError, TypeError):
        universe = None
    with desk.paper.transaction() as db:
        state = repo.current(db)
        if state != old or not eligible(state) or desk.stop_agent.is_set():
            return
        now = now_ist()
        reason = readiness(db, desk, state)
        if not is_nse_cash_session_open(now) or (not state["position"] and is_past_entry_cutoff(now)):
            reason = "Trading window closed"
        if not reason and universe and now.time() < time(9, 20):
            return mark(
                db,
                state,
                now,
                "Scheduled",
                "Watchlist loaded · first candle at 09:20 IST",
                prepared=str(now.date()),
            )
        if reason:
            return mark(db, state, now, "Blocked", reason)
        if (
            not universe
            or next(iter(stamps)) != int(now.timestamp()) // 300 * 300 - 300
            or now.timestamp() % 300 >= 105
        ):
            mark(db, state, now, "Blocked", "Missing or stale Dhan candles · retrying")
            return "retry"
        trading.advance(db, state, universe)
        status = (
            "Awaiting approval" if state["pending"] else "Monitoring" if state["position"] else "Running"
        )
        if not eligible(state):
            status = state["status"]
        mark(db, state, now, status, state["message"], lastCycle=now.isoformat(timespec="seconds"))


def failed(desk):
    with desk.paper.transaction() as db:
        state = repo.current(db)
        if eligible(state):
            mark(db, state, now_ist(), "Blocked", "Cycle failed - check session and data. Retrying.")


async def worker(desk):
    """Drain in-flight ledger work before releasing the worker lease."""
    calendar = day = retry = None
    delay = 15
    while not desk.stop_agent.is_set():
        try:
            now = now_ist()
            if day != now.date() or (retry and now >= retry):
                calendar, day, retry = None, now.date(), None
            state = await asyncio.to_thread(prepare, desk, calendar, now)
            if desk.stop_agent.is_set():
                return
            if state == "calendar":
                calendar = await nse_public.load_holidays()
                if not any(d.startswith(str(now.year) + "-") for d in calendar):
                    retry = now + timedelta(minutes=5)
                continue
            outcome = await asyncio.to_thread(execute, desk, state) if state else None
            delay = min(60, delay * 2) if outcome == "retry" else 15
        except Exception as exc:  # noqa: BLE001 - keep this desk alive without logging broker payloads
            log.warning("Paper autopilot unavailable (%s)", type(exc).__name__)
            try:
                await asyncio.to_thread(failed, desk)
            except Exception:  # noqa: BLE001 - the ledger itself can be unavailable during recovery
                log.warning("Paper autopilot status could not be saved")
        try:
            await asyncio.wait_for(desk.stop_agent.wait(), timeout=delay)
        except TimeoutError:
            pass
