from decimal import Decimal
from typing import Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, StrictBool, model_validator
from schemas.market_schema import STRATEGIES
from schemas.m1_discovery_schema import Symbol


class Setup(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    mode: Literal["PAPER", "LIVE"] = "PAPER"
    execution: Literal["Manual", "Automatic"] = "Manual"
    watchlist: list[Symbol] = Field(default=["DEMO"], min_length=1, max_length=12)
    strategy: str = Field(default="EMA", pattern="^(" + "|".join(STRATEGIES) + ")$")
    capital: Decimal = Field(default=Decimal("100000"), gt=0, le=10**9, decimal_places=2)
    allocation: Decimal = Field(default=Decimal("25000"), gt=0, decimal_places=2)
    loss: Decimal = Field(default=Decimal("500"), gt=0, decimal_places=2)
    dailyLimit: Decimal = Field(default=Decimal("1500"), gt=0, decimal_places=2)
    limit: int = Field(default=4, ge=1, le=30)
    slippage: Decimal = Field(default=Decimal("5"), ge=0, le=100)
    minScore: int = Field(default=60, ge=0, le=100)
    trailing: StrictBool = True
    requireApproval: StrictBool = True

    @model_validator(mode="after")
    def coherent(self):
        if self.allocation > self.capital or not self.loss <= self.dailyLimit <= self.capital:
            raise ValueError("Check capital, exposure and loss limits")
        if len(set(self.watchlist)) != len(self.watchlist):
            raise ValueError("Remove repeated symbols")
        if "DEMO" in self.watchlist and (len(self.watchlist) > 1 or self.mode == "LIVE"):
            raise ValueError("DEMO is a standalone paper replay")
        return self


class Command(BaseModel):
    model_config = ConfigDict(extra="forbid")
    key: UUID
    action: Literal["Start", "Autopilot", "Pause", "Resume", "Stop", "Emergency", "Approve", "Reject", "Exit"]
    config: Setup | None = None
    session_id: str | None = None
    approval: UUID | None = None
    authorization: str = Field(default="", max_length=80)
