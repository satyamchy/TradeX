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
from schemas.m2_analysis_schema import (  # noqa: E402
    AnalysisRequest,
    AnalysisResponse,
    BatchAnalysisRequest,
    BatchAnalysisResponse,
    Research,
    StockInput,
)
from config.analysis_settings import M2Settings  # noqa: E402
from .analysis.analysis import analyze_stock, analyze_stocks, get_service  # noqa: E402

__all__ = [
    "AnalysisRequest", "AnalysisResponse", "BatchAnalysisRequest", "BatchAnalysisResponse",
    "M2Settings", "PROFILES", "Profile", "Research", "StockInput",
    "analyze_stock", "analyze_stocks", "get_profile", "get_service",
]
