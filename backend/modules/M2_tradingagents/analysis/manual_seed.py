"""Operator-supplied NSE candidate, in the shape consumed by TradingAgents."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ManualStockSeed(BaseModel):
    model_config = ConfigDict(extra="forbid")

    symbol: str = Field(pattern=r"^[A-Z0-9][A-Z0-9&-]{0,31}$")
    exchange: Literal["NSE"] = "NSE"
    security_id: str | None = Field(default=None, pattern=r"^[0-9]{1,12}$")

    @field_validator("symbol", mode="before")
    @classmethod
    def normalize_symbol(cls, value: object) -> object:
        return value.strip().upper().removesuffix(".NS") if isinstance(value, str) else value
