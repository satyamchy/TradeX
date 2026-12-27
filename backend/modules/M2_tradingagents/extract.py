"""Convert TradingAgents' final graph state into TradeX's ``Research`` block and rating.

Fixes versus the old adapter:
  * bull_bear_analysis is built from the REAL bull and bear arguments + the research
    manager's verdict (the old code only passed the manager's summary).
  * risk_assessment uses the three risk analysts once each (the combined ``history``
    field already contains all three, so including it duplicated the text).
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .errors import redact
from schemas.m2_analysis_schema import Rating, Research

_BUY = {"buy", "overweight"}
_SELL = {"sell", "underweight"}


def map_rating(raw: Any) -> Rating:
    """TradingAgents 5-tier rating -> BUY / HOLD / SELL. Anything unreadable -> REVIEW."""
    if not isinstance(raw, str):
        return "REVIEW"
    value = raw.strip().casefold()
    if value in _BUY:
        return "BUY"
    if value == "hold":
        return "HOLD"
    if value in _SELL:
        return "SELL"
    return "REVIEW"


def text(value: Any) -> str | None:
    """Clean report text: strip, redact secrets, ``None`` when empty."""
    if isinstance(value, (list, tuple)):
        value = "\n".join(str(v) for v in value if isinstance(v, str))
    if not isinstance(value, str):
        return None
    cleaned = redact(value.strip())
    return cleaned or None


def _sections(*pairs: tuple[str, Any]) -> str | None:
    parts = []
    for title, body in pairs:
        body_text = text(body)
        if body_text:
            parts.append(f"## {title}\n{body_text}")
    return "\n\n".join(parts) or None


def build_research(state: Mapping[str, Any]) -> Research:
    debate = state.get("investment_debate_state")
    debate = debate if isinstance(debate, Mapping) else {}
    risk = state.get("risk_debate_state")
    risk = risk if isinstance(risk, Mapping) else {}
    return Research(
        technical_report=text(state.get("market_report")),
        fundamental_report=text(state.get("fundamentals_report")),
        news_report=text(state.get("news_report")),
        sentiment_report=text(state.get("sentiment_report")),
        bull_bear_analysis=_sections(
            ("Bull Researcher", debate.get("bull_history")),
            ("Bear Researcher", debate.get("bear_history")),
            ("Research Manager Verdict", state.get("investment_plan")),
        ),
        trader_plan=text(state.get("trader_investment_plan")),
        risk_assessment=_sections(
            ("Aggressive Analyst", risk.get("aggressive_history")),
            ("Conservative Analyst", risk.get("conservative_history")),
            ("Neutral Analyst", risk.get("neutral_history")),
        ),
    )
