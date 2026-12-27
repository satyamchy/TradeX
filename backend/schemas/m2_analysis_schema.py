"""Pydantic contracts for Module 2: what goes in (from Module 1 or manual) and what comes out (to Module 3)."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from config.analysis_profiles import ALL_ANALYSTS, get_profile
from utils.tickers import base_symbol, exchange_of, to_yahoo_ticker

IST = timezone(timedelta(hours=5, minutes=30))  # India has no DST, so a fixed offset is exact


def ist_today() -> date:
    return datetime.now(IST).date()


# ----------------------------------------------------------------------------- input


class StockInput(BaseModel):
    """One stock. Matches an item of Module 1's ``candidates`` list exactly."""

    model_config = ConfigDict(extra="ignore")

    symbol: str
    exchange: str = "NSE"
    security_id: str | None = None   # Dhan id from Module 1; passed through untouched for Modules 3/4


def _check_analysts(value: list[str] | None) -> list[str] | None:
    if value is None:
        return None
    cleaned = [item.strip().lower() for item in value]
    unknown = sorted(set(cleaned) - set(ALL_ANALYSTS))
    if not cleaned or unknown or len(set(cleaned)) != len(cleaned):
        raise ValueError(f"analysts must be a non-empty unique subset of {list(ALL_ANALYSTS)}")
    return cleaned


def _check_date(value: date | None) -> date | None:
    if value is not None and value > ist_today():
        raise ValueError("analysis_date cannot be in the future")
    return value


class AnalysisRequest(BaseModel):
    """Analyse ONE stock.

    ``{"symbol": "RELIANCE", "analysis_profile": "INTRADAY", "analysis_date": "2026-11-05"}``
    ``symbol`` may be plain (RELIANCE + exchange) or already suffixed (RELIANCE.NS).
    ``analysis_date`` defaults to today (IST). For non-US stocks TradingAgents only serves
    fundamentals for today's date, so avoid back-dating if you use the fundamentals analyst.
    """

    model_config = ConfigDict(extra="forbid")

    symbol: str
    exchange: str = "NSE"
    security_id: str | None = None
    analysis_profile: str = "INTRADAY"
    analysis_date: date | None = None
    analysts: list[str] | None = Field(default=None, description="Override the profile's analyst list")
    use_dhan: bool | None = Field(
        default=None,
        description="True/False = ask for Dhan/Yahoo prices; None = follow M2_DHAN_USE_BY_DEFAULT. "
                    "Ignored (with a warning) unless M2_DHAN_ENABLED=true.")

    @field_validator("analysis_date")
    @classmethod
    def check_date(cls, value: date | None) -> date | None:
        return _check_date(value)

    @field_validator("analysts")
    @classmethod
    def check_analysts(cls, value: list[str] | None) -> list[str] | None:
        return _check_analysts(value)

    @field_validator("analysis_profile")
    @classmethod
    def check_profile(cls, value: str) -> str:
        return get_profile(value).name

    @model_validator(mode="after")
    def check_symbol(self):
        to_yahoo_ticker(self.symbol, self.exchange)  # raises ValueError on a bad symbol/exchange
        return self

    @property
    def ticker(self) -> str:
        return to_yahoo_ticker(self.symbol, self.exchange)


class BatchAnalysisRequest(BaseModel):
    """Analyse several stocks. ``stocks`` takes plain names or Module 1 candidate objects."""

    model_config = ConfigDict(extra="forbid")

    stocks: list[StockInput | str] = Field(min_length=1, max_length=100)
    exchange: str = "NSE"                      # used for plain-string stocks
    analysis_profile: str = "INTRADAY"
    analysis_date: date | None = None
    analysts: list[str] | None = None
    use_dhan: bool | None = None               # see AnalysisRequest.use_dhan

    @field_validator("analysis_date")
    @classmethod
    def check_date(cls, value: date | None) -> date | None:
        return _check_date(value)

    @field_validator("analysts")
    @classmethod
    def check_analysts(cls, value: list[str] | None) -> list[str] | None:
        return _check_analysts(value)

    @field_validator("analysis_profile")
    @classmethod
    def check_profile(cls, value: str) -> str:
        return get_profile(value).name

    def items(self) -> list[tuple[StockInput, dict]]:
        """(stock, shared options) pairs; plain strings take the batch exchange."""
        shared = {
            "analysis_profile": self.analysis_profile,
            "analysis_date": self.analysis_date,
            "analysts": self.analysts,
            "use_dhan": self.use_dhan,
        }
        stocks = [s if isinstance(s, StockInput) else StockInput(symbol=s, exchange=self.exchange)
                  for s in self.stocks]
        return [(stock, shared) for stock in stocks]


# ---------------------------------------------------------------------------- output


class Research(BaseModel):
    """Report keys follow TradeX's Module 2 contract. ``None`` = that analyst did not run."""

    technical_report: str | None = None
    fundamental_report: str | None = None
    news_report: str | None = None
    sentiment_report: str | None = None
    bull_bear_analysis: str | None = None
    trader_plan: str | None = None
    risk_assessment: str | None = None


class LLMInfo(BaseModel):
    provider: str | None = None
    quick_provider: str | None = None
    deep_provider: str | None = None
    quick_model: str | None = None
    deep_model: str | None = None


class AnalysisError(BaseModel):
    type: str
    message: str
    transient: bool = False   # True = a retry may help (rate limit, timeout, 5xx)


class KnowledgeInfo(BaseModel):
    """Which knowledge text was attached to the agents' prompts (for audit; the text itself is not echoed)."""

    source: str            # "file" today, "db" later
    version: str           # short content hash: changes whenever the text changes
    chars: int
    truncated: bool = False


Rating = Literal["BUY", "HOLD", "SELL", "REVIEW"]
# Where the price history came from. DHAN_FAILED = Dhan was required, failed, and fallback was off.
DataSource = Literal["YAHOO", "DHAN", "DHAN_WITH_YAHOO_FALLBACK", "DHAN_FAILED"]


class AnalysisResponse(BaseModel):
    """The JSON handed to Module 3.

    ``rating`` is the broad signal Module 3 consumes (BUY / HOLD / SELL). ``REVIEW`` means the
    agents produced no readable rating: Module 3 must treat it as REJECT, never as HOLD.
    ``source_rating`` keeps TradingAgents' original 5-tier rating (Buy, Overweight, Hold,
    Underweight, Sell) so Module 3 can still tell "Buy" from "Overweight".
    """

    analysis_id: str
    symbol: str                        # Yahoo ticker, e.g. RELIANCE.NS
    base_symbol: str                   # RELIANCE (what Module 3 / Dhan use)
    exchange: str
    security_id: str | None = None
    status: Literal["COMPLETED", "FAILED"]
    rating: Rating | None = None
    source_rating: str | None = None
    final_decision: str | None = None  # Portfolio Manager's final write-up
    research: Research = Field(default_factory=Research)
    analysis_profile: str
    analysis_date: date
    analysts: list[str] = Field(default_factory=list)
    llm: LLMInfo = Field(default_factory=LLMInfo)
    data_source: DataSource = "YAHOO"
    knowledge: KnowledgeInfo | None = None
    warnings: list[str] = Field(default_factory=list)
    error: AnalysisError | None = None
    report_path: str | None = None     # relative to M2 data dir (HTML report)
    started_at: datetime
    completed_at: datetime
    duration_seconds: float
    reported_tokens: dict[str, int] | None = None


class BatchAnalysisResponse(BaseModel):
    status: Literal["SUCCESS", "PARTIAL", "FAILED"]
    total: int
    completed: int
    failed: int
    results: list[AnalysisResponse]


def failed_stub_fields(symbol: str, exchange: str) -> dict:
    """Best-effort identity for a request that was rejected before it could be validated."""
    cleaned = (symbol or "").strip().upper() or "UNKNOWN"
    return {"symbol": cleaned, "base_symbol": base_symbol(cleaned), "exchange": exchange_of(cleaned, exchange)}


# Desk evidence contracts are independent of the optional TradingAgents preview.
from uuid import UUID, uuid4
from pydantic import AwareDatetime
from schemas.m1_discovery_schema import StockDiscoveryResult, Symbol

AnalysisMode = Literal["TECHNICAL", "AI_ASSISTED", "DEEP_RESEARCH"]


class ManualAnalysis(BaseModel):
    model_config = ConfigDict(extra="forbid")
    symbol: Symbol
    analysis_mode: AnalysisMode = "TECHNICAL"
    horizon: Literal["INTRADAY","SWING","SHORT_TERM"] = "INTRADAY"
    provider: Literal["AUTO","DHAN","YAHOO_FINANCE"] = "AUTO"
    minutes: Literal[5,15] = 5


class M2AnalysisRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    analysis_id: UUID = Field(default_factory=uuid4)
    correlation_id: str
    discovery: StockDiscoveryResult
    analysis_mode: AnalysisMode = "TECHNICAL"
    reuse_market_data: bool = True
    reuse_indicators: bool = True
    reuse_news: bool = True
    candle_cache_reference: str | None = None
    requested_at: AwareDatetime = Field(default_factory=lambda: datetime.now(IST))

    @model_validator(mode="after")
    def validate_identity(self):
        d = self.discovery
        if self.correlation_id != d.correlation_id or d.exchange != "NSE":
            raise ValueError("Mismatched discovery scope")
        if self.candle_cache_reference and self.candle_cache_reference != f"{d.scan_id}:{d.symbol}":
            raise ValueError("Mismatched candle reference")
        for stamp in (d.data_timestamp,d.expiry):
            if datetime.fromisoformat(stamp).tzinfo is None:
                raise ValueError("Timezone required")
        return self


class StockFinding(BaseModel):
    symbol: Symbol
    summary: str = Field(min_length=1,max_length=3000)
    exposure: str = ""
    contradictions: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)


class StockAnalysisResult(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    analysis_id: UUID
    correlation_id: str
    discovery_id: str
    symbol: Symbol
    exchange: str
    security_id: str | None
    trading_horizon: str
    analysis_mode: AnalysisMode
    recommendation: Literal["REJECT","WATCH","CONSIDER_LONG"]
    reasoning: list[str]
    strategy: str | None
    suggested_entry: float | None = None
    target: float | None = None
    stop_loss: float | None = None
    invalidation_conditions: list[str]
    risks: list[str]
    evidence: StockDiscoveryResult
    candle_cache_reference: str | None = None
    data_freshness: Literal["CURRENT","PRIOR_CLOSE","STALE","INCOMPLETE"]
    data_timestamp: AwareDatetime
    expiry: AwareDatetime
    confidence: float | None = Field(None,ge=0,le=1)
    finding: StockFinding | None = None
    direction: str
    reports: dict[str,str]
    provider: str = "LOCAL_TECHNICAL"
