"""Authenticated TradeX dashboard."""
import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Request, HTTPException
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware
from .broker import DhanBroker
from .scanner.service import Scanner
from fastapi.responses import RedirectResponse
from .worker import single_worker
from app.dhan.auth import Account
from app.dhan import SingleFlight
from app.command import session_service
from routes import command_routes
from .market import Market
from .router import step
from .paper import PaperBroker
from modules.M5_position_monitoring.agents.position_guardian.service import GuardianService

from hashlib import sha256
from time import perf_counter
from app.trading.nse_session import now_ist
from uuid import uuid4
import logging
from types import SimpleNamespace
from sqlalchemy import select
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from config.database import connect
from config.init_db import initialize
from config.settings import hosts, origins, ROOT, cookie
from config.auth_middleware import guard, identity
from models.accounts import User, CONTROL_FIELDS

from routes import auth_routes, broker_routes, user_routes, trading_routes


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


class Desks:
    def __init__(self, db):
        self.db = db
        self.items = {}
        self.lock = asyncio.Lock()

    async def get(self, user):
        async with self.lock:
            if user.id in self.items:
                return self.items[user.id]
            with self.db() as db:
                current = db.get(User,user.id)
                if not current.active or current.role == "VIEWER":
                    raise HTTPException(403)
            auth = await asyncio.to_thread(Account.load, self.db, user.id)
            client = auth.client if auth else ""
            state = SimpleNamespace(account={"status":"Not fetched" if auth else "Offline"},
                                    auth=auth, reads=SingleFlight())
            state.paper = await asyncio.to_thread(PaperBroker,self.db.kw["bind"],user.id)
            state.paper.owner_id = 1 if user.legacy else int(user.id[:15],16)
            state.paper.controls = {key: getattr(current,key) for key in CONTROL_FIELDS}
            state.market = Market(DhanBroker(session=auth))
            state.scanner = await asyncio.to_thread(Scanner,state.paper,state.market)
            scope = sha256(client.encode()).hexdigest()[:20]
            state.guardian = GuardianService(state.paper,state.market,scope)
            state.activity = None  # desk events are persisted atomically in activity_logs
            state.tasks = []
            if auth:
                await asyncio.to_thread(auth.maintain)
                state.tasks.append(asyncio.create_task(auth.schedule()))
            self.items[user.id] = state
            return state

    async def stop(self, uid):
        async with self.lock:
            state = self.items.pop(uid,None)
            if not state:
                return
            state.scanner.cancel.set()
            for task in state.tasks:
                task.cancel()
            await asyncio.gather(*state.tasks,return_exceptions=True)
            if state.auth:
                await asyncio.to_thread(state.auth.close)
            if state.scanner.thread:
                await asyncio.to_thread(state.scanner.thread.join)


@asynccontextmanager
async def lifespan(app):
    db = app.state.db = connect()
    desks = app.state.desks = Desks(db)
    with single_worker(db.kw["bind"]):
        try:
            initialize(db)
            with db() as session:
                users = session.scalars(select(User).where(User.active,User.role!="VIEWER")).all()
            for user in users:
                await desks.get(user)
            yield
        finally:
            for uid in list(desks.items):
                await desks.stop(uid)
            db.kw["bind"].dispose()


app = FastAPI(title="TradeX", lifespan=lifespan,openapi_url=None)


app.post("/api/v1/broker/refresh")(refresh_account)
app.post("/api/v1/monitor/refresh")(refresh_monitor)


@app.exception_handler(RequestValidationError)
async def invalid(request, exc):
    return JSONResponse({"detail":[{"loc":e["loc"],"msg":e["msg"]} for e in exc.errors()]},422)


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
            await asyncio.to_thread(request.state.desk.paper.record,row)



app.middleware("http")(guard)
app.add_middleware(CORSMiddleware,allow_origins=origins,allow_credentials=True,
                   allow_methods=["GET","POST"],allow_headers=["Content-Type","X-TradeX"])
app.add_middleware(TrustedHostMiddleware,allowed_hosts=hosts)


# Service diagnostics. No dedicated dashboard page.
@app.get("/api/v1/health")
async def health(request: Request):
    desk = request.state.desk
    session = await asyncio.to_thread(session_service.snapshot,desk)
    return dict(ready=True,dhan=desk.account["status"],
                execution=session["config"]["mode"] if session else "PAPER")


# Activity and Analytics API call history.
@app.get("/api/v1/activity")
def activity(request: Request):
    return {"rows":request.state.desk.paper.activity()}


# Dashboard and shared workspace data, including Orders, Funds and Trades.
@app.get("/api/v1/snapshot")
async def snapshot(request: Request):
    return await trading_routes.snapshot(request.state.desk,request.state.user.role)


# Live updates for the workspace and restricted viewer dashboard.
@app.websocket("/api/v1/events")
async def desk_events(ws: WebSocket):
    if ws.headers.get("origin") not in origins:
        return await ws.close(code=4403)
    state = ws.app.state
    try:
        while True:
            user, _, target = await asyncio.to_thread(identity,state.db,ws.cookies.get(cookie()),ws.url.path)
            desk = await state.desks.get(target)
            if ws.application_state.name == "CONNECTING":
                await ws.accept()
            await ws.send_json(await trading_routes.snapshot(desk,user.role))
            await asyncio.sleep(2)
    except HTTPException as exc:
        await ws.close(code=4000+exc.status_code)
    except (WebSocketDisconnect,OSError):
        pass


# Direct Stock Scanner link redirects to the frontend hash route.
@app.get("/scanner",include_in_schema=False)
def scanner_page():
    return RedirectResponse("/#/scanner")


for module in (auth_routes,user_routes,broker_routes,trading_routes,command_routes):
    app.include_router(module.router)
dist = ROOT.parent / "frontend/dist"
if dist.exists():
    app.mount("/", StaticFiles(directory=dist, html=True))
