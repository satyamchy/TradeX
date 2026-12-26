from typing import Literal
from uuid import UUID
from pydantic import BaseModel, Field
from schemas.market_schema import Query as Instrument, STRATEGIES
from schemas.m1_discovery_schema import Symbol


class Receipt(BaseModel):
    id:str=Field(max_length=64)
    read:bool


class Strategy(BaseModel):
    atr:float|None=Field(None,ge=0.5,le=4)
    name:str=Field(pattern="^("+"|".join(STRATEGIES)+")$")
    enabled:bool


class Research(Instrument):
    key:UUID
    kind:Literal["stock","test","review","strategy"]="stock"


class Watchlist(BaseModel):
    symbols:list[Symbol]=Field(max_length=12)


class AgentPreference(BaseModel):
    agent:Literal["discovery","ai","comparison","guardian","review","weekly"]
    enabled:bool


class DailyStudy(Instrument):
    horizon:Literal["SWING","LONG_TERM"]
