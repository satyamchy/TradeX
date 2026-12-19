from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, model_validator

Price = Annotated[Decimal,Field(gt=0,max_digits=12,decimal_places=2)]
Qty = Annotated[int,Field(gt=0,le=10000000)]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Rules(Strict):
    reason: str = Field(default="",max_length=1000)
    target: Price | None = None
    percent: Decimal | None = Field(default=None,gt=0,le=1000,decimal_places=2)
    cutoff: Price | None = None
    trail: Decimal | None = Field(default=None,gt=0,lt=100,decimal_places=2)
    quantity: Qty | None = None
    auto: bool = False
    interval: int = Field(default=0,ge=0,le=1440)

    @model_validator(mode="after")
    def valid(self):
        if self.target and self.percent:
            raise ValueError("Choose target price or percentage")
        if self.auto and not (self.cutoff or self.target or self.percent or self.trail):
            raise ValueError("Set an exit rule first")
        if 0 < self.interval < 5:
            raise ValueError("Schedule at least five minutes apart")
        return self


class Command(Strict):
    key: UUID
    action: Literal["analyse","all","save","sell","approve","reject"]
    position: str = Field(default="",max_length=180)
    rules: Rules | None = None
    quantity: Qty | None = None
    limit: Price | None = None
    approval: UUID | None = None
    version: int = Field(default=0,ge=0)


class Evidence(Strict):
    symbol: str
    average: Decimal = Field(gt=0)
    price: Decimal = Field(gt=0)
    quantity: Qty
    timestamp: str
    reason: str
    strategy: str | None = None
    original: str | None = None
    indicators: dict = Field(default_factory=dict)
    news: str | None = None
    sentiment: str | None = None


class Advice(Strict):
    recommendation: Literal["HOLD","BOOK_PROFIT","PARTIAL_EXIT","SET_TARGET","TRAILING_STOP","EXIT_RECOMMENDED"]
    sellPrice: Price
    cutoff: Price
    confidence: float = Field(ge=0,le=1)
    reasoning: str = Field(min_length=1,max_length=1600)
    risk: str = Field(min_length=1,max_length=1000)
