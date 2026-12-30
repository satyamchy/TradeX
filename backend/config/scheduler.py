"""Desk lifespan and per-user worker ownership."""
from models import accounts
import asyncio
from contextlib import asynccontextmanager, ExitStack
import logging
import os

from fastapi import HTTPException
from modules.M4_execution.gateways.desk_broker import DhanBroker
from modules.M1_stock_selection.scanner.service import Scanner
from config.worker import LedgerBusy, single_worker
from config.settings import validate
from modules.M4_execution.gateways.dhan_auth import Account
from modules.M4_execution.gateways.dhan_service import SingleFlight
from modules.M2_tradingagents.analysis.market import Market
from modules.M3_decision_engine.session.paper import PaperBroker
from modules.M3_decision_engine.session import autopilot
from modules.M5_position_monitoring.guardian.service import GuardianService

from hashlib import sha256
from types import SimpleNamespace
from config.database import connect
from config.init_db import initialize
from models.accounts import User, CONTROL_FIELDS



async def scheduled_discovery(scanner):
    from modules.M1_stock_selection.discovery import start_due_profile
    while True:
        await asyncio.sleep(30)
        try:
            await asyncio.to_thread(start_due_profile,scanner)
        except Exception as exc:
            logging.warning("Scheduled discovery unavailable (%s)",type(exc).__name__)


class Desks:
    def __init__(self, db):
        self.db = db
        self.ready = False
        self.failed = False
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
            state.tasks = [asyncio.create_task(scheduled_discovery(state.scanner))]
            if auth:
                await asyncio.to_thread(auth.maintain)
                state.tasks.append(asyncio.create_task(auth.schedule()))
            state.stop_agent = asyncio.Event()
            state.agent_task = asyncio.create_task(autopilot.worker(state))
            self.items[user.id] = state
            return state

    async def stop(self, uid):
        async with self.lock:
            state = self.items.pop(uid,None)
            if not state:
                return
            state.scanner.cancel.set()
            state.stop_agent.set()
            await state.agent_task
            for task in state.tasks:
                task.cancel()
            await asyncio.gather(*state.tasks,return_exceptions=True)
            if state.auth:
                await asyncio.to_thread(state.auth.close)
            if state.scanner.thread:
                await asyncio.to_thread(state.scanner.thread.join)


async def activate(desks):
    await asyncio.to_thread(initialize, desks.db)
    with desks.db() as session:
        users = accounts.active_desks(session)
    for user in users:
        await desks.get(user)
    desks.ready = True
    logging.info("TradeX desk worker active")


async def take_over(desks, leases, stopping):
    engine = desks.db.kw["bind"]
    try:
        while not stopping.is_set():
            try:
                await asyncio.wait_for(stopping.wait(), timeout=2)
                return
            except asyncio.TimeoutError:
                pass
            try:
                await asyncio.to_thread(leases.enter_context, single_worker(engine))
            except LedgerBusy:
                continue
            await activate(desks)
            return
    except Exception:
        desks.failed = True
        logging.exception("TradeX desk takeover failed")
        for uid in list(desks.items):
            await desks.stop(uid)


@asynccontextmanager
async def lifespan(app):
    db = app.state.db = connect()
    engine = db.kw["bind"]
    desks = app.state.desks = Desks(db)
    stopping = asyncio.Event()
    takeover = None
    with ExitStack() as leases:
        leases.callback(engine.dispose)
        try:
            try:
                leases.enter_context(single_worker(engine))
            except LedgerBusy:
                if engine.dialect.name != "postgresql" or not os.getenv("RENDER_EXTERNAL_HOSTNAME"):
                    raise
                validate()
                logging.warning("Waiting for the previous TradeX worker to release PostgreSQL")
                takeover = asyncio.create_task(take_over(desks, leases, stopping))
            else:
                await activate(desks)
            yield
        finally:
            stopping.set()
            if takeover:
                await takeover
            desks.ready = False
            for uid in list(desks.items):
                await desks.stop(uid)
