from datetime import date
from models import trading_session
from fastapi import Request, Query
from modules.M3_decision_engine.session import trading as session_service
from modules.M2_tradingagents.analysis import backtest as backtest_service
from schemas.m3_command_schema import Command, Setup


def paper_log(request: Request, day: date):
    with request.state.desk.paper.transaction() as db:
        return trading_session.audit_day(db, day)


def command(body: Command, request: Request):
    return session_service.control(request.state.desk, body)


def advance(request: Request):
    desk = request.state.desk
    def run():
        try:
            session_service.cycle(desk)
        except Exception:
            session_service.unavailable(desk)
            raise
        return session_service.snapshot(desk)
    return desk.reads.read("command-cycle", run, cache=False)


def history(
    request: Request,
    search: str = Query("", max_length=96),
    session: str = Query("", max_length=64),
    decision: str = Query("", pattern="^(BUY|SELL|BLOCK|WAIT)?$"),
    offset: int = Query(0, ge=0),
):
    return session_service.journeys(
        request.state.desk, search=search.strip(), decision=decision, offset=offset, session=session
    )


def backtest(body: Setup, request: Request):
    return backtest_service.run(request.state.desk, body)


def sessions(request: Request, offset: int = Query(0, ge=0)):
    return session_service.sessions(request.state.desk, offset)
