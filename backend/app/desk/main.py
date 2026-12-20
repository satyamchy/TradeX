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
from .market import Market
from .router import step
from .paper import PaperBroker
from modules.M5_position_monitoring.agents.position_guardian.service import GuardianService
from modules.M6_activity import events
from modules.M6_activity.store import ActivityStore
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
from config.database import connect, ledger, bind_ledger, migrate_ownership
from config.init_db import initialize
from config.settings import hosts, origins, ROOT, cookie
from config.auth_middleware import guard, identity
from models.accounts import User, Broker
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
        latest.pop("RecentTrades",None)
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
            path = bind_ledger(user)
            state = SimpleNamespace(account={"status":"Checking Dhan"})
            state.paper = PaperBroker(path)
            state.paper.owner_id = 1 if user.legacy else int(user.id[:15],16)
            state.market = Market(DhanBroker(client,token))
            state.scanner = Scanner(state.paper,state.market)
            scope = sha256(client.encode()).hexdigest()[:20]
            state.guardian = GuardianService(state.paper,state.market,scope)
            migrate_ownership(path,user.id)
            state.activity = ActivityStore.open(path)
            sink = events.install(state.activity)
            try:
                with events.scope(owner=state.paper.owner_id):
                    state.tasks = [asyncio.create_task(scheduled(state.guardian)),
                                   asyncio.create_task(monitor(state)),
                                   asyncio.create_task(refresh(DhanBroker(client,token),state.guardian,state))]
            finally:
                events.restore(sink)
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
            if state.activity:
                await asyncio.to_thread(state.activity.stop)


@asynccontextmanager
async def lifespan(app):
    db = app.state.db = connect()
    desks = app.state.desks = Desks(db)
    ledger().parent.mkdir(parents=True,exist_ok=True)
    with single_worker(ledger()):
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


@app.get("/api/v1/health")
async def health(request: Request):
    return dict(ready=True,dhan=request.state.desk.account["status"],execution="PAPER")


@app.get("/api/v1/activity")
def activity(request: Request):
    return {"rows":request.state.desk.paper.activity()}


@app.get("/api/v1/snapshot")
async def snapshot(request: Request):
    return await trading_routes.snapshot(request.state.desk,request.state.user.role)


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


@app.get("/scanner",include_in_schema=False)
def scanner_page():
    return RedirectResponse("/#/scanner")


for module in (auth_routes,user_routes,broker_routes,trading_routes):
    app.include_router(module.router)
dist = ROOT.parent / "frontend/dist"
if dist.exists():
    app.mount("/", StaticFiles(directory=dist, html=True))
