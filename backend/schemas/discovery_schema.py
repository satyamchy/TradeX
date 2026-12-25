from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

Symbol = Annotated[str, Field(pattern=r"^[A-Z0-9&.-]{1,24}$")]
WEIGHTS = dict(volume=20, momentum=20, trend=15, breakout=15, sector=10, liquidity=10, relative=10)
UNIVERSES = ["Nifty 100","Nifty 50","Nifty 200","Nifty 500","Watchlist"]


class Profile(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    mode: Literal["MANUAL","AUTOMATIC","HYBRID"] = "AUTOMATIC"
    universe: str = "Nifty 100"
    provider: Literal["Yahoo","Dhan","AUTO","DHAN","YAHOO_FINANCE"] = "AUTO"
    refresh: bool = False
    horizon: Literal["INTRADAY","SWING"] = "INTRADAY"
    symbols: list[Symbol] = Field(default_factory=list,max_length=100)
    minutes: Literal[5,15] = 5
    momentum: bool = True
    unusual: bool = False
    longTrend: bool = False
    breakout: bool = False
    minPrice: float = Field(100,ge=0)
    maxPrice: float | None = Field(None,gt=0)
    minVolume: float = Field(1.5,ge=0)
    minTurnover: float = Field(10000000,ge=0)
    minRsi: float = Field(50,ge=0,le=100)
    maxRsi: float = Field(70,ge=0,le=100)
    minChange: float = 1
    maxChange: float = 3
    minScore: float = Field(0,ge=0,le=100)
    limit: int = Field(10,ge=1,le=10)
    forward: int = Field(0,ge=0,le=10)
    aboveVwap: bool = True
    bullish: bool = True
    strongSector: bool = True
    weights: dict[str,Annotated[int,Field(ge=0,le=100)]] = Field(default_factory=lambda:WEIGHTS.copy())

    @model_validator(mode="after")
    def valid(self):
        if self.universe not in UNIVERSES or not (self.momentum or self.unusual or self.longTrend or self.breakout):
            raise ValueError("Choose a universe and at least one scanner")
        if (self.mode!="AUTOMATIC" or self.universe=="Watchlist") and not self.symbols:
            raise ValueError("Add at least one symbol")
        if self.maxChange<self.minChange or self.maxRsi<self.minRsi or (self.maxPrice and self.maxPrice<=self.minPrice):
            raise ValueError("Invalid range")
        if self.forward>self.limit or set(self.weights)!=set(WEIGHTS) or sum(self.weights.values())!=100:
            raise ValueError("Check weights and forwarding limit")
        return self


class Forward(BaseModel):
    id: str = Field(pattern="^[0-9a-f]{32}$")
    symbols: list[Symbol] = Field(min_length=1,max_length=100)
