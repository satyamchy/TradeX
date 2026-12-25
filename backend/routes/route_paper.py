from typing import Literal

from fastapi import APIRouter, Header, HTTPException, Request

from controllers import trading_controller
from schemas.market_schema import Query
from schemas.trading_schema import Command, Study, Watch

router = APIRouter(prefix="/api/v1")


# Market Watch chart and candle history.
@router.post("/market")
def market(q: Query, request: Request):
    """Completed regular-session NSE candles. DEMO always uses synthetic data."""
    return trading_controller.market(request.state.desk, q)


# Strategies and Signals evaluation.
@router.post("/signals")
def signals(q: Study, request: Request):
    """Latest completed bar and prior crossover events, analysis only."""
    return trading_controller.research(request.state.desk, q, False)


# Backtesting results for the selected strategy.
@router.post("/backtest")
def historical(q: Study, request: Request):
    """One share per trade. Flat round-trip cost and no overnight carry."""
    return trading_controller.research(request.state.desk, q, True)


# Trading page manual orders, automation and risk settings.
@router.post("/paper")
def paper(cmd: Command, request: Request, x_tradex: Literal["local"] = Header()):  # noqa: V107 - framework parameter
    """Paper only. Use a unique request key. Pausing preserves exit checks."""
    try:
        return {"message":trading_controller.step(request.state.desk,cmd.wallet,cmd)}
    except (UnicodeError,ZeroDivisionError):
        raise HTTPException(503,"Invalid market response") from None
    except ValueError as e:
        raise HTTPException(422,str(e)) from None


# Strategy choices on Strategies and Signals and Backtesting.
@router.get("/strategies")
def strategies():
    """Manual research strategies. Automated paper execution uses the saved wallet strategy."""
    return trading_controller.strategies()


# Market Watch watchlist quotes.
@router.post("/quotes")
def quotes(watch: Watch, request: Request):
    """One Dhan quote request for the selected watchlist."""
    return trading_controller.quotes(request.state.desk, watch)


# Market Watch quick EMA scan. Stock Scanner uses /scanner/run.
@router.post("/scan")
def scan(watch: Watch, request: Request):
    """Evaluate the latest completed 5-minute EMA crossover for each symbol."""
    return trading_controller.scan(request.state.desk, watch)
