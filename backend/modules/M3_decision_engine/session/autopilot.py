"""One recurring NSE paper session per opted-in desk, under the desk worker lease."""

import asyncio
import logging
from datetime import time, timedelta

from models import trading_session as repo
from modules.M1_stock_selection import factors, nse_public
from modules.M2_tradingagents.analysis import paper_advice
from modules.M3_decision_engine.session import trading
from modules.M6_activity.reports import paper_session_report
from utils.nse_session import is_nse_cash_session_open, is_past_entry_cutoff, now_ist

log = logging.getLogger(__name__)


# NSE/CMTR/78111, 22 December 2026. Cash-market weekday closures only.
# Keep the fallback local to scheduled paper sessions. Special sessions are excluded.
CASH_HOLIDAYS_2027 = frozenset(
    "2027-01-26 2027-03-10 2027-03-22 2027-03-26 2027-04-14 2027-04-15 "
    "2027-04-19 2027-05-17 2027-06-16 2027-10-29".split()
)


def paper_calendar(dates, year, month=None):
    # NSE/CMTR/71775. Only this month is covered by the 2026 fallback.
    if year == 2026 and month == 12 and not any(day.startswith("2026-") for day in dates):
        return set(dates) | {"2026-12-25"}
    if year == 2027 and not any(day.startswith("2027-") for day in dates):
        return set(dates) | CASH_HOLIDAYS_2027
    return dates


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
    state["autopilot"]["riskBlock"] = reason
    if reason:
        return reason
    if not trading.dhan_ready(desk):
        notice = "Reconnect Dhan in Settings. Yahoo Finance available for paper checks."
        if not state["autopilot"].get("notice"):
            repo.audit(db, state, "Broker alert", notice, provider="Dhan", outcome="error",
                       watchlist=state["config"]["watchlist"])
            state["autopilot"]["notice"] = notice


def mark(db, state, now, status, detail, **fields):
    agent = state["autopilot"]
    if (agent["status"], agent["detail"]) != (status, detail) or "lastCycle" in fields:
        repo.audit(db, state, status, detail, watchlist=state["config"]["watchlist"])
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
            return mark(db, state, now, "Scheduled", "Paper schedule ready · waiting for 09:15 IST")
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
        mark(db, state, now, "Monitoring" if state["position"] else "Scanning", "Checking paper market data")
        return state


def paper_history(desk, state, cfg):
    """Use one complete source per batch. Never stitch prices or change a live session."""
    if not eligible(state):
        raise ValueError("Expected active paper session")
    agent = state["autopilot"]
    now = now_ist()
    failures = []
    notice = ""
    cooldown = agent.get("dhanRetry", 0)
    auth = desk.auth
    if not trading.dhan_ready(desk) and auth and hasattr(auth, "maintain"):
        # Account.maintain enforces eligibility, account version and opt-in generation.
        try:
            auth.maintain()
        except Exception:
            failures.append(("Dhan", None, "Automatic credential recovery unavailable"))
    if not trading.dhan_ready(desk):
        notice = "Reconnect Dhan in Settings. Trying Yahoo Finance for paper only."
        failures.append(("Dhan", None, notice))
    elif cooldown > now.timestamp():
        notice = agent.get("notice", "")
    else:
        cooldown = 0
        try:
            return fetch_batch(desk, cfg, "DHAN"), "Dhan", failures, "", cooldown
        except factors.CandleFailure as exc:
            failures.append(("Dhan", exc.symbol, str(exc)))
            if str(exc) == "Dhan authentication failed":
                cooldown = now.timestamp() + 300
                notice = "Reconnect Dhan in Settings. Automatic recovery unavailable."
                before = auth.status().get("lastRenewal")
                try:
                    auth.maintain()
                    if trading.dhan_ready(desk) and auth.status().get("lastRenewal") != before:
                        return fetch_batch(desk, cfg, "DHAN"), "Dhan", failures, "", 0
                except Exception:
                    failures.append(("Dhan", exc.symbol, "Recovery or candle retry failed"))
            elif "Access denied" in str(exc):
                cooldown = now.timestamp() + 3600
                notice = "Dhan data denied. Check Data API access and token in Settings."
            else:
                notice = "Dhan candles unavailable. Trying Yahoo Finance for paper only."
    try:
        return fetch_batch(desk, cfg, "YAHOO_FINANCE"), "Yahoo Finance", failures, notice, cooldown
    except factors.CandleFailure as exc:
        failures.append(("Yahoo Finance", exc.symbol, str(exc)))
        return None, "Unavailable", failures, notice, cooldown


def fetch_batch(desk, cfg, provider):
    now = now_ist()
    expected = int(now.timestamp()) // 300 * 300 - 300
    try:
        data = factors.load(desk, cfg, strict=True, provider=provider)
        stamps = set()
        for symbol in cfg["watchlist"]:
            stamp = data[symbol][-1]["time"]
            stamps.add(stamp)
            if now.time() >= time(9, 20) and stamp != expected:
                raise factors.CandleFailure(symbol, "Stale or incomplete five-minute candle")
        if len(stamps) != 1 or set(data) != set(cfg["watchlist"]):
            raise ValueError("Misaligned")
        return data
    except factors.CandleFailure:
        raise
    except (OSError, LookupError, TypeError, ValueError):
        raise factors.CandleFailure(None, "Missing or misaligned candle data") from None


def advisory(desk, old, universe, source):
    if not universe or old["position"] or now_ist().time() < time(9, 20):
        return None
    with desk.paper.transaction() as db:
        if repo.current(db) != old or repo.check_controls(db, old, "BUY"):
            return None
        enabled, owner, saved = repo.paper_advisors(db)
    if not enabled:
        return "Local technical", {}, []

    def allowed():
        now = now_ist()
        if desk.stop_agent.is_set() or not is_nse_cash_session_open(now) or is_past_entry_cutoff(now):
            return False
        if now.timestamp() % 300 >= 85:
            return False
        with desk.paper.transaction() as db:
            return (repo.current(db) == old and not repo.check_controls(db, old, "BUY")
                    and repo.paper_advisors(db) == (enabled, owner, saved))

    return paper_advice.review(universe, source, saved, owner, allowed)


def execute(desk, old):
    if not eligible(old):
        return
    cfg = old["config"]
    if old["position"]:
        cfg = dict(cfg, watchlist=[old["position"]["symbol"]])
    universe, source, failures, notice, cooldown = paper_history(desk, old, cfg)
    advice = advisory(desk, old, universe, source)
    with desk.paper.transaction() as db:
        state = repo.current(db)
        if state != old or not eligible(state) or desk.stop_agent.is_set():
            return
        now = now_ist()
        reason = readiness(db, desk, state)
        if not is_nse_cash_session_open(now) or (not state["position"] and is_past_entry_cutoff(now)):
            reason = "Trading window closed"
        agent = state["autopilot"]
        agent.update(source=source, dhanRetry=cooldown, notice=notice)
        for provider, symbol, message in failures:
            repo.audit(db, state, "Candle error", message, symbol=symbol, provider=provider,
                       minutes=5, outcome="error")
        if reason:
            return mark(db, state, now, "Blocked", reason)
        if universe is None:
            message = failures[-1][2]
            mark(db, state, now, "Blocked", "No usable paper feed. " + message, dataFailure=True)
            return "retry"
        stamps = {bars[-1]["time"] for bars in universe.values()}
        for symbol, bars in universe.items():
            repo.audit(db, state, "Candle fetch", source + " watchlist history received", symbol=symbol,
                       provider=source, minutes=5, candle=bars[-1]["time"], count=len(bars))
        if now.time() < time(9, 20):
            return mark(db, state, now, "Scheduled", "Watchlist loaded. First candle at 09:20 IST",
                        prepared=str(now.date()), dataFailure=False)
        if advice:
            name, trends, attempts = advice
            agent.update(advisor=name, trends=trends)
            for provider, result in attempts:
                repo.audit(db, state, "AI review", result, provider=provider,
                           outcome="ok" if result == "Validated" else "error")
            repo.audit(db, state, "Advisory evidence", "Technical analysis remains authoritative",
                       provider=name, trends=trends, candle=next(iter(stamps)))
        if (
            not universe
            or next(iter(stamps)) != int(now.timestamp()) // 300 * 300 - 300
            or now.timestamp() % 300 >= 105
        ):
            for symbol in cfg["watchlist"]:
                repo.audit(db, state, "Candle validation", "Missing, stale or misaligned five-minute candles",
                           symbol=symbol, outcome="error", expected=int(now.timestamp()) // 300 * 300 - 300,
                           received=universe[symbol][-1]["time"] if universe else None)
            state["autopilot"]["dataFailure"] = True
            mark(db, state, now, "Blocked", "Missing or stale paper candles · retrying")
            return "retry"
        state["autopilot"]["dataFailure"] = False
        repo.audit(db, state, "Market data", "Aligned, completed five-minute " + source + " candles",
                   candle=next(iter(stamps)), symbols=list(universe))
        trading.advance(db, state, universe)
        status = (
            "Awaiting approval" if state["pending"] else "Monitoring" if state["position"] else "Running"
        )
        if not eligible(state):
            status = state["status"]
        mark(db, state, now, status, state["message"], lastCycle=now.isoformat(timespec="seconds"))


def failed(desk, step):
    with desk.paper.transaction() as db:
        state = repo.current(db)
        if eligible(state):
            mark(db, state, now_ist(), "Blocked", f"{step} failed. Retrying.")


async def worker(desk):
    """Drain in-flight ledger work before releasing the worker lease."""
    calendar = day = retry = None
    delay = 15
    while not desk.stop_agent.is_set():
        step = "Account and schedule checks"
        try:
            now = now_ist()
            if day != now.date() or (retry and now >= retry):
                calendar, day, retry = None, now.date(), None
            state = await asyncio.to_thread(prepare, desk, calendar, now)
            if desk.stop_agent.is_set():
                return
            if state == "calendar":
                step = "NSE trading calendar"
                dates = await nse_public.load_holidays()
                calendar = paper_calendar(dates, now.year, now.month)
                if not any(d.startswith(str(now.year) + "-") for d in dates):
                    retry = now + timedelta(minutes=5)
                continue
            if state:
                step = "Position monitoring" if state["position"] else "Watchlist evaluation"
            outcome = await asyncio.to_thread(execute, desk, state) if state else None
            delay = min(60, delay * 2) if outcome == "retry" else 15
        except Exception as exc:  # noqa: BLE001 - keep this desk alive without logging broker payloads
            log.warning("Paper autopilot unavailable (%s)", type(exc).__name__)
            try:
                await asyncio.to_thread(failed, desk, step)
            except Exception:  # noqa: BLE001 - the ledger itself can be unavailable during recovery
                log.warning("Paper autopilot status could not be saved")
        try:
            await asyncio.wait_for(desk.stop_agent.wait(), timeout=delay)
        except TimeoutError:
            pass
