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
from .discovery import worker
from .market import Market
from .router import step
from .paper import PaperBroker
from modules.M5_position_monitoring.agents.position_guardian.service import GuardianService
from modules.M6_activity import events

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
from models.accounts import User, Broker, CONTROL_FIELDS
from app.shared.security import decrypt_secret
from routes import auth_routes, broker_routes, user_routes, trading_routes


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

async def refresh(broker,guardian,state):
    while True:
        latest = await asyncio.to_thread(broker.account)
        try:
            await asyncio.to_thread(guardian.sync,latest)
        except Exception:
            logging.exception("Guardian reconciliation failed")
            await asyncio.to_thread(guardian.sync,{})
        if latest.get("Orders") or latest.get("Trades"):
            from modules.M6_activity.workspace import observe_broker
            try:
                await asyncio.to_thread(observe_broker,state,latest)
            except Exception:
                logging.warning("Unable to record broker observations")
        latest.pop("RecentTrades",None)
        if latest["status"].startswith("Authentication failed") and state.account["status"]!=latest["status"]:
            with state.paper.transaction() as db:
                db.event("broker",None,uuid4().hex,dict(module="M6",action="Broker authentication failed",status="FAILED"))
        state.account = latest
        await asyncio.sleep(15 if latest["status"] == "Connected" else 60)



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
                row = db.get(Broker,user.id)
                client = decrypt_secret(row.client) if row else ""
                token = decrypt_secret(row.token) if row else ""
            state = SimpleNamespace(account={"status":"Checking Dhan"})
            state.paper = await asyncio.to_thread(PaperBroker,self.db.kw["bind"],user.id)
            state.paper.owner_id = 1 if user.legacy else int(user.id[:15],16)
            state.paper.controls = {key: getattr(current,key) for key in CONTROL_FIELDS}
            state.market = Market(DhanBroker(client,token))
            state.scanner = await asyncio.to_thread(Scanner,state.paper,state.market)
            scope = sha256(client.encode()).hexdigest()[:20]
            state.guardian = GuardianService(state.paper,state.market,scope)
            state.activity = None  # desk events are persisted atomically in activity_logs
            with events.scope(owner=state.paper.owner_id):
                state.tasks = [asyncio.create_task(worker(state)),asyncio.create_task(scheduled(state.guardian)),
                               asyncio.create_task(monitor(state)),
                               asyncio.create_task(refresh(DhanBroker(client,token),state.guardian,state))]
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
    return dict(ready=True,dhan=request.state.desk.account["status"],execution="PAPER")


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


for module in (auth_routes,user_routes,broker_routes,trading_routes):
    app.include_router(module.router)
dist = ROOT.parent / "frontend/dist"
if dist.exists():
    app.mount("/", StaticFiles(directory=dist, html=True))
