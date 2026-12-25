from datetime import date
from typing import Literal
from pydantic import BaseModel, Field

STRATEGIES = ('EMA', 'SMA', 'VWAP', 'Opening range', 'Volume', 'Retest', 'Previous day', 'RSI', 'Bollinger', 'Supertrend')


class Query(BaseModel):
    journey: str | None = Field(None,pattern="^[a-f0-9]{32}$")
    source: Literal["Synthetic","Dhan","Yahoo","AUTO","DHAN","YAHOO_FINANCE"]="AUTO"
    exchange: Literal["NSE","BSE"]="NSE"
    refresh: bool=False
    strategy: str = Field(default="EMA",pattern="^("+"|".join(STRATEGIES)+")$")
    symbol: str = Field(pattern=r"^[A-Z0-9&.-]{1,24}$")
    minutes: Literal[1,5,15,25,30,60,1440] = 5
    start: date | None = None
    end: date | None = None
    fast: int = Field(default=9, ge=2, le=50)
    slow: int = Field(default=21, ge=3, le=100)
    atr_multiplier:float=Field(1,ge=0.5,le=4)


