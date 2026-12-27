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
    horizon: Literal["INTRADAY","SWING","SHORT_TERM"] = "INTRADAY"
    news: bool = False
    sector: str = Field("",max_length=100)
    marketLeaders: bool = False
    openingRange: bool = False
    retest: bool = False
    analysisMode: Literal["STRATEGY_ONLY","TECHNICAL","AI_ASSISTED","DEEP_RESEARCH","DIRECT_STRATEGY"] = "TECHNICAL"
    allocationPct: float = Field(100,gt=0,le=100)
    capitalLimit: float | None = Field(None,gt=0)
    maxSpreadPct: float | None = Field(None,gt=0)
    minEps: float | None = None
    reserved: float = Field(0,ge=0)
    lotSize: int = Field(1,ge=1)
    minQuantity: int = Field(1,ge=1)
    p1: float = Field(75,ge=0,le=100)
    p2: float = Field(50,ge=0,le=100)
    scheduleAt: str | None = Field(None,pattern=r"^(09|1[0-5]):[0-5][0-9]$")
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
    limit: int = Field(10,ge=1,le=50)
    forward: int = Field(0,ge=0,le=5)
    aboveVwap: bool = True
    bullish: bool = True
    strongSector: bool = True
    weights: dict[str,Annotated[int,Field(ge=0,le=100)]] = Field(default_factory=lambda:WEIGHTS.copy())

    @model_validator(mode="after")
    def valid(self):
        if self.p2>=self.p1 or self.scheduleAt and not "09:15"<=self.scheduleAt<="15:30":
            raise ValueError("Check priority thresholds or NSE schedule")
        if "minutes" not in self.model_fields_set and self.horizon!="INTRADAY":
            self.minutes=15
        if "weights" not in self.model_fields_set and self.horizon!="INTRADAY":
            trend = 25 if self.horizon=="SWING" else 35
            self.weights.update(trend=trend,volume=10,momentum=45-trend)
        if "weights" not in self.model_fields_set:
            self.weights.update(news=5 if self.news else 0,market=5 if self.marketLeaders else 0)
            self.weights["breakout"]=WEIGHTS["breakout"]-(self.weights["news"]+self.weights["market"])
        if self.universe not in UNIVERSES or not (self.momentum or self.unusual or self.longTrend or self.breakout or self.marketLeaders or self.news or self.openingRange or self.retest or self.mode=="MANUAL"):
            raise ValueError("Choose a universe and at least one scanner")
        if (self.mode!="AUTOMATIC" or self.universe=="Watchlist") and not self.symbols:
            raise ValueError("Add at least one symbol")
        if self.maxChange<self.minChange or self.maxRsi<self.minRsi or (self.maxPrice and self.maxPrice<=self.minPrice):
            raise ValueError("Invalid range")
        if self.forward>self.limit or set(self.weights)-{"news","market","fundamentals"}!=set(WEIGHTS) or sum(self.weights.values())!=100:
            raise ValueError("Check weights and forwarding limit")
        return self


class Forward(BaseModel):
    analysis_mode: Literal["TECHNICAL","AI_ASSISTED","DEEP_RESEARCH"] | None = None
    id: str = Field(pattern="^[0-9a-f]{32}$")
    symbols: list[Symbol] = Field(min_length=1,max_length=100)


class Saved(BaseModel):
    name:str=Field(min_length=1,max_length=60)
    config:Profile


class StockDiscoveryResult(BaseModel):
    discovery_id: str
    scan_id: str
    correlation_id: str
    symbol: Symbol
    exchange: str
    security_id: str | None
    trading_horizon: Literal["INTRADAY","SWING","SHORT_TERM"]
    discovery_methods: list[str]
    matched_strategies: list[str]
    selection_score: float = Field(ge=0,le=100)
    priority: Literal["P1","P2","P3"]
    score_breakdown: dict[str,float]
    selection_reason: str
    market_snapshot: dict
    technical_indicators: dict
    sector_context: dict
    news_evidence: list[dict]
    affordability_status: str
    data_timestamp: str
    expiry: str
    recommended_analysis_mode: Literal["STRATEGY_ONLY","TECHNICAL","AI_ASSISTED","DEEP_RESEARCH"]
    warnings: list[str]
