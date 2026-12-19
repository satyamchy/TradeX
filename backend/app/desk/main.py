"""Local, single-user TradeX dashboard."""
import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware
from app.trading.nse_session import is_nse_cash_session_open
from .broker import DhanBroker
from .scanner.service import Scanner
from .scanner.routes import router as scanner_router
from fastapi.responses import RedirectResponse
from .worker import single_worker
from .market import Market
from .router import router, step
from .paper import PaperBroker
from modules.M5_position_monitoring.agents.position_guardian.service import GuardianService
from modules.M5_position_monitoring.agents.position_guardian.store import recent
from modules.M5_position_monitoring.agents.position_guardian.routes import router as guardian_router
from modules.M6_activity import events
from modules.M6_activity.store import ActivityStore
from hashlib import sha256
from time import perf_counter
from app.trading.nse_session import now_ist
from uuid import uuid4
import logging
import os


async def monitor(state):
    while True:
        for wallet in ("DEMO","NSE"):
            try:
                await asyncio.to_thread(step,state,wallet)
            except Exception:
                logging.exception("Paper monitoring failed for %s",wallet)
        try:
            await asyncio.to_thread(state.guardian.monitor)
        except Exception:
            logging.exception("Guardian monitoring failed")
        await asyncio.sleep(3)


async def scheduled(guardian):
    while True:
        try:
            await asyncio.to_thread(guardian.analyse,scheduled=True)
        except Exception:
            logging.exception("Guardian scheduled analysis failed")
        await asyncio.sleep(30)

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")
account = {"status": "Checking Dhan…"}


async def refresh(broker,guardian):
    global account
    while True:
        latest = await asyncio.to_thread(broker.account)
        try:
            await asyncio.to_thread(guardian.sync,latest)
        except Exception:
            logging.exception("Guardian reconciliation failed")
            await asyncio.to_thread(guardian.sync,{})
        latest.pop("RecentTrades",None)
        account = latest
        await asyncio.sleep(15 if account["status"] == "Connected" else 60)


@asynccontextmanager
async def lifespan(app):
    app.state.market = Market(DhanBroker())
    path = Path(os.getenv("TRADEX_LEDGER", ROOT / "data/desk.sqlite3"))
    path.parent.mkdir(parents=True,exist_ok=True)
    with single_worker(path):
        async with running(app,path):
            yield


@asynccontextmanager
async def running(app,path):
    global account
    account = {"status": "Checking Dhan…"}
    app.state.paper = PaperBroker(path)
    app.state.scanner = Scanner(app.state.paper,app.state.market)
    scope = sha256(os.getenv("DHAN_CLIENT_ID","").encode()).hexdigest()[:20]
    app.state.guardian = GuardianService(app.state.paper,app.state.market,scope)
    app.state.activity = ActivityStore.open(path)
    token = events.install(app.state.activity)
    research = asyncio.create_task(scheduled(app.state.guardian))
    worker = asyncio.create_task(monitor(app.state))
    task = asyncio.create_task(refresh(DhanBroker(),app.state.guardian))
    try:
        yield
    finally:
        scanner = app.state.scanner
        scanner.cancel.set()
        if scanner.thread:
            await asyncio.to_thread(scanner.thread.join)
        worker.cancel()
        task.cancel()
        research.cancel()
        await asyncio.gather(worker,task,research,return_exceptions=True)
        events.restore(token)
        if app.state.activity:
            await asyncio.to_thread(app.state.activity.stop)


app = FastAPI(title="TradeX · Local paper desk", lifespan=lifespan)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])


@app.get("/api/v1/health")
async def health():
    """Dashboard readiness is independent of Dhan availability."""
    return dict(ready=dist.joinpath("index.html").exists(), dhan=account["status"],execution="PAPER")


@app.middleware("http")
async def audit(request, call_next):
    started = perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        response.headers["Cache-Control"] = "no-store"
        return response
    finally:
        path = request.url.path
        modules = {"market":"M2","scan":"M2","quotes":"M1","signals":"M3","backtest":"M3","paper":"M5"}
        action = path.split("/")[-1]
        if path == "/api/v1/"+action and action in modules:
            row = dict(at=now_ist().isoformat(timespec="seconds"),module=modules[action],
                       action=action,status=status,ms=round((perf_counter()-started)*1000,1),
                       requestId=uuid4().hex[:12])
            await asyncio.to_thread(app.state.paper.record,row)


@app.get("/api/v1/activity")
def activity():
    """Latest API calls, excluding credentials, bodies, query strings and market ticks."""
    return {"rows":app.state.paper.activity()}


@app.get("/api/v1/snapshot")
async def snapshot():
    """Return Dhan funds and account books without any authentication material."""
    wallets = {name: await asyncio.to_thread(app.state.paper.snapshot,name) for name in ("DEMO","NSE")}
    guardian = await asyncio.to_thread(app.state.guardian.view)
    exits = await asyncio.to_thread(recent,app.state.paper,app.state.guardian.scope)
    return dict(account=account, guardian=guardian, guardianExits=exits, scanner=app.state.scanner.current, wallets=wallets, session=is_nse_cash_session_open())


@app.websocket("/api/v1/events")
async def desk_events(ws: WebSocket):
    if ws.headers.get("origin") != "http://" + ws.headers.get("host", ""):
        return await ws.close()
    await ws.accept()
    try:
        while True:
            await ws.send_json(await snapshot())
            await asyncio.sleep(2)
    except (WebSocketDisconnect, OSError):
        pass


@app.get("/scanner",include_in_schema=False)
def scanner_page():
    return RedirectResponse("/#/scanner")


app.include_router(scanner_router)
app.include_router(guardian_router)
app.include_router(router)
dist = ROOT.parent / "frontend/dist"
if dist.exists():
    app.mount("/", StaticFiles(directory=dist, html=True))
