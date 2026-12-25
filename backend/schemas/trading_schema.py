from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID
from pydantic import BaseModel, Field
from schemas.market_schema import Query, STRATEGIES


class Study(Query):
    capital: Decimal = Field(default=Decimal("100000"), gt=0, max_digits=14, decimal_places=2)
    cost: Decimal = Field(default=Decimal("1"), ge=0, max_digits=10, decimal_places=2)


class Command(BaseModel):
    key: UUID
    wallet: Literal["DEMO","NSE"]
    action: Literal["BUY","SELL","exit","Running","Stopped","Paused","Emergency","select","settings","approve_entry","reject_entry","policy"]
    approval: UUID | None = None
    requireApproval: bool = True
    expectedSymbol: str | None = None
    journey: str | None = Field(None,pattern="^[a-f0-9]{32}$")
    maxPositions: int | None=Field(None,ge=1,le=2)
    strategy: str = Field(default="EMA",pattern="^("+"|".join(STRATEGIES)+")$")
    symbol: str = Field(default="RELIANCE",pattern=r"^[A-Z0-9&.-]{1,24}$")
    quantity: int = Field(default=1,ge=1,le=100000)
    distance: Decimal = Field(default=Decimal("1"),gt=0,max_digits=8,decimal_places=2)
    allocation: Decimal = Field(default=Decimal("25000"),gt=0,max_digits=12,decimal_places=2)
    loss: Decimal = Field(default=Decimal("500"),gt=0,max_digits=10,decimal_places=2)
    dailyLimit: Decimal = Field(default=Decimal("1500"),gt=0,max_digits=10,decimal_places=2)
    limit: int = Field(default=10,ge=1,le=100)
    trailing: bool = False


class Watch(BaseModel):
    refresh: bool = False
    source: Literal["AUTO","DHAN","YAHOO_FINANCE"]="AUTO"
    symbols: list[Annotated[str,Field(pattern=r"^[A-Z0-9&.-]{1,24}$")]] = Field(min_length=1,max_length=12)
