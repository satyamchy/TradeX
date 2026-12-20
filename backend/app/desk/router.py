from datetime import date
from .rules import RULES
from typing import Annotated, Literal
from decimal import Decimal
from uuid import UUID
from .strategy import backtest, evaluate, signal
from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import BaseModel, Field

router = APIRouter(prefix="/api/v1")


class Query(BaseModel):
    strategy: str = Field(default="EMA",pattern="^("+"|".join(RULES)+")$")
    symbol: str = Field(pattern=r"^[A-Z0-9&.-]{1,24}$")
    minutes: Literal[1,5,15,30] = 5
    start: date | None = None
    end: date | None = None
    fast: int = Field(default=9, ge=2, le=50)
    slow: int = Field(default=21, ge=3, le=100)


@router.post("/market")
def market(q: Query, request: Request):
    """Completed regular-session NSE candles. DEMO always uses synthetic data."""
    if q.fast >= q.slow:
        raise HTTPException(422, "Fast period must be shorter than slow")
    try:
        return request.state.desk.market.load(q)
    except (UnicodeError,ZeroDivisionError):
        raise HTTPException(503,"Invalid market response") from None
    except ValueError as e:
        raise HTTPException(422, str(e)) from None
    except Exception:
        raise HTTPException(503, "Dhan data unavailable. Check permissions or retry later.") from None





class Study(Query):
    capital: Decimal = Field(default=Decimal("100000"), gt=0, max_digits=14, decimal_places=2)
    cost: Decimal = Field(default=Decimal("1"), ge=0, max_digits=10, decimal_places=2)


@router.post("/signals")
def signals(q: Study, request: Request):
    """Latest completed bar and prior crossover events, analysis only."""
    return evaluate(q, market(q, request))


@router.post("/backtest")
def historical(q: Study, request: Request):
    """One share per trade. Flat round-trip cost and no overnight carry."""
    return backtest(q, market(q, request))






class Command(BaseModel):
    key: UUID
    wallet: Literal["DEMO","NSE"]
    action: Literal["BUY","SELL","exit","Running","Stopped","Paused","Emergency","select","settings"]
    symbol: str = Field(default="RELIANCE",pattern=r"^[A-Z0-9&.-]{1,24}$")
    quantity: int = Field(default=1,ge=1,le=100000)
    distance: Decimal = Field(default=Decimal("1"),gt=0,max_digits=8,decimal_places=2)
    allocation: Decimal = Field(default=Decimal("25000"),gt=0,max_digits=12,decimal_places=2)
    loss: Decimal = Field(default=Decimal("500"),gt=0,max_digits=10,decimal_places=2)
    dailyLimit: Decimal = Field(default=Decimal("1500"),gt=0,max_digits=10,decimal_places=2)
    limit: int = Field(default=10,ge=1,le=100)
    trailing: bool = False


def step(state, wallet, cmd=None):
    s = state.paper.snapshot(wallet)
    if not cmd and not s["position"] and s["mode"]!="Running":
        return
    q = Query(symbol=cmd.symbol if cmd and cmd.action=="select" else s["symbol"])
    if wallet=="DEMO":
        q.start, q.end = date(2026,1,5), date(2026,1,9)
    try:
        bars = state.market.load(q)["bars"]
    except Exception:
        bars = []
    return state.paper.process(wallet,q,bars,cmd)


@router.post("/paper")
def paper(cmd: Command, request: Request, x_tradex: Literal["local"] = Header()):
    """Paper only. Use a unique request key. Pausing preserves exit checks."""
    try:
        return {"message":step(request.state.desk,cmd.wallet,cmd)}
    except (UnicodeError,ZeroDivisionError):
        raise HTTPException(503,"Invalid market response") from None
    except ValueError as e:
        raise HTTPException(422,str(e)) from None


@router.get("/strategies")
def strategies():
    """Manual research strategies. Automated execution remains pinned to EMA."""
    return {k:rule[1] for k,rule in RULES.items()}





class Watch(BaseModel):
    symbols: list[Annotated[str,Field(pattern=r"^[A-Z0-9&.-]{1,24}$")]] = Field(min_length=1,max_length=12)


@router.post("/quotes")
def quotes(watch: Watch, request: Request):
    """One Dhan quote request for the selected watchlist."""
    try:
        return {"rows":request.state.desk.market.quotes(watch.symbols)}
    except Exception:
        raise HTTPException(503,"Quotes unavailable · check Dhan access") from None


@router.post("/scan")
def scan(watch: Watch, request: Request):
    """Evaluate the latest completed 5-minute EMA crossover for each symbol."""
    rows = []
    for symbol in watch.symbols:
        q = Query(symbol=symbol)
        try:
            data = market(q,request)
            bars = data["bars"]
            latest = signal(q,bars,len(bars)-1)
            rows.append({k:latest[k] for k in ("symbol","side","timestamp","reason")})
        except HTTPException:
            rows.append(dict(symbol=symbol,side="Unavailable"))
    return {"rows":rows}
