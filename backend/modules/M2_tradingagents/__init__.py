"""Module 2 - AI Analysis (TradingAgents).

    from modules.M2_tradingagents import analyze_stock, analyze_stocks

    result = analyze_stock("RELIANCE")                    # one stock, manual
    batch  = analyze_stocks(["TCS", "INFY"])              # several stocks
    batch  = analyze_stocks(module1_response["candidates"])   # straight from Module 1

Importing this package does NOT load any LLM library or touch the network.
"""

from __future__ import annotations

import sys
from pathlib import Path

# The upstream TradingAgents source lives in ./vendor/tradingagents, kept untouched.
# Putting ./vendor on sys.path lets its own ``import tradingagents...`` lines work unchanged.
_VENDOR = str(Path(__file__).resolve().parent / "vendor")
if _VENDOR not in sys.path:
    sys.path.insert(0, _VENDOR)

from config.analysis_profiles import PROFILES, Profile, get_profile  # noqa: E402
from schemas.analysis_schema import (  # noqa: E402
    AnalysisRequest,
    AnalysisResponse,
    BatchAnalysisRequest,
    BatchAnalysisResponse,
    Research,
    StockInput,
)
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from .service import TradingAgentsService
from config.analysis_settings import M2Settings  # noqa: E402

_default_service: TradingAgentsService | None = None


def get_service() -> TradingAgentsService:
    """Shared service built from environment settings (created on first use)."""
    global _default_service
    if _default_service is None:
        from .service import TradingAgentsService
        _default_service = TradingAgentsService()
    return _default_service


def analyze_stock(symbol: str, *, exchange: str = "NSE", analysis_profile: str = "INTRADAY",
                  analysis_date=None, security_id: str | None = None,
                  analysts: list[str] | None = None, use_dhan: bool | None = None) -> AnalysisResponse:
    """Analyse one stock and return the JSON-ready result for Module 3."""
    request = AnalysisRequest(symbol=symbol, exchange=exchange, security_id=security_id,
                              analysis_profile=analysis_profile, analysis_date=analysis_date,
                              analysts=analysts, use_dhan=use_dhan)
    return get_service().analyze(request)


def analyze_stocks(stocks, *, exchange: str = "NSE", analysis_profile: str = "INTRADAY",
                   analysis_date=None, analysts: list[str] | None = None,
                   use_dhan: bool | None = None) -> BatchAnalysisResponse:
    """Analyse many stocks: names, or Module 1 ``candidates`` dicts."""
    batch = BatchAnalysisRequest(stocks=list(stocks), exchange=exchange, analysis_profile=analysis_profile,
                                 analysis_date=analysis_date, analysts=analysts, use_dhan=use_dhan)
    return get_service().analyze_many(batch)


__all__ = [
    "AnalysisRequest", "AnalysisResponse", "BatchAnalysisRequest", "BatchAnalysisResponse",
    "M2Settings", "PROFILES", "Profile", "Research", "StockInput",
    "analyze_stock", "analyze_stocks", "get_profile", "get_service",
]
