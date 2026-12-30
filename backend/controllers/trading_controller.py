from datetime import date
import logging
from schemas.market_schema import Query
from time import perf_counter
from fastapi import HTTPException, Request
from modules.M2_tradingagents.analysis.strategy import evaluate, backtest, signal
from modules.M6_activity import events, workspace
from models.guardian import history
import asyncio
from modules.M3_decision_engine.session import trading as session_service
from utils.nse_session import is_nse_cash_session_open
from models.guardian import recent


async def snapshot(desk, role):
    wallets = {name: await asyncio.to_thread(desk.paper.snapshot,name) for name in ("DEMO","NSE")}
    if role == "VIEWER":
        return {"balances":{key:{k:w[k] for k in ("cash","unrealized")} for key,w in wallets.items()}}
    guardian = await asyncio.to_thread(desk.guardian.view)
    exits = await asyncio.to_thread(recent,desk.paper,desk.guardian.scope)
    token = desk.auth.status() if desk.auth else None
    if token and (getattr(desk.auth, "blocked", False) or getattr(desk.auth, "closed", False)):
        token = {**token, "status": "Blocked"}
    return dict(command=await asyncio.to_thread(session_service.snapshot, desk),account={**desk.account,"tokenStatus":token}, guardian=guardian, guardianExits=exits,
                scanner=desk.scanner.current, wallets=wallets, session=is_nse_cash_session_open())


def market(desk, q):
    if q.fast >= q.slow:
        raise HTTPException(422, "Fast period must be shorter than slow")
    try:
        data=desk.market.load(q)
        if q.journey:
            workspace.market_event(desk,q,data)
        return data
    except PermissionError:
        raise HTTPException(403, "Dhan candle read denied. Check the token and market data subscription.") from None
    except BlockingIOError:
        raise HTTPException(429, "Market data rate limit reached. Retry later.") from None
    except (UnicodeError,ZeroDivisionError):
        raise HTTPException(503,"Invalid market response") from None
    except ValueError as e:
        raise HTTPException(422, str(e)) from None
    except Exception:
        raise HTTPException(503, "Market data unavailable. Check the provider connection or retry later.") from None


def research(desk, q, test):
    q.atr_multiplier = desk.paper.atr(q.strategy)
    data = market(desk, q)
    start = perf_counter()
    result = (backtest if test else evaluate)(q, data)
    return workspace.record_research(desk, q, data, test, result, start)


def portfolio(desk):
    return {"rows": desk.guardian.view()}


def guardian_events(desk, position):
    if ":" in position and not position.startswith(desk.guardian.scope + ":"):
        raise HTTPException(404, "Unknown position")
    return {"rows": history(desk.paper, position)}


def guardian_command(desk, body):
    token = events.install(desk.activity)
    try:
        return desk.guardian.command(body)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from None
    finally:
        events.restore(token)


def activity(desk):
    return {"rows": desk.paper.activity()}


def step(state, wallet, cmd=None):
    s = state.paper.snapshot(wallet)
    if not cmd and not s["position"] and s["mode"]!="Running":
        return
    q = Query(source="DHAN", refresh=True, symbol=cmd.symbol if cmd and cmd.action=="select" else s["symbol"])
    q.strategy = s.get("strategy","EMA")
    if wallet=="DEMO":
        q.start, q.end = date(2026,1,5), date(2026,1,9)
    try:
        bars = state.market.load(q)["bars"]
    except Exception:
        bars = []
    return state.paper.process(wallet,q,bars,cmd)


async def refresh_account(request: Request):
    state = request.state.desk
    def load():
        latest = state.market.broker.account()
        try:
            state.guardian.sync(latest)
        except Exception:
            logging.warning("Guardian reconciliation failed")
            state.guardian.sync({})
        if latest.get("Orders") or latest.get("Trades"):
            from modules.M6_activity.workspace import observe_broker
            observe_broker(state,latest)
        latest.pop("RecentTrades",None)
        if not latest.get("synced") and state.account.get("synced"):
            latest = dict(state.account, status=latest["status"], stale=True, verified=False)
        state.account = latest
        return latest
    return await asyncio.to_thread(state.reads.read, "books", load, cache=False)


async def refresh_monitor(request: Request):
    state = request.state.desk
    def load():
        for wallet in ("DEMO","NSE"):
            step(state,wallet)
        state.guardian.monitor()
        return {"ok": True}
    return await asyncio.to_thread(state.reads.read, "monitor", load, cache=False)


def quotes(desk, watch):
    try:
        return desk.market.quote_snapshot(watch.symbols,watch.refresh)
    except PermissionError:
        raise HTTPException(403, "Dhan quote read unavailable. Check the token and market data subscription.") from None
    except BlockingIOError:
        raise HTTPException(429, "Quote rate limit reached. Retry later.") from None
    except Exception:
        raise HTTPException(503,"Quotes unavailable · check Dhan access") from None


def scan(desk, watch):
    rows = []
    for symbol in watch.symbols:
        q = Query(symbol=symbol,source=watch.source,refresh=watch.refresh)
        try:
            data = market(desk, q)
            bars = data["bars"]
            latest = signal(q,bars,len(bars)-1)
            rows.append(dict(**{k:latest[k] for k in ("symbol","side","timestamp","reason")},provider=data["source"],fetchedAt=data["fetchedAt"]))
        except HTTPException:
            rows.append(dict(symbol=symbol,side="Unavailable"))
    return {"rows":rows}

def strategies() -> dict[str, str]:
    from modules.M2_tradingagents.analysis.rules import RULES
    return {name: rule[1] for name, rule in RULES.items()}
