"""Evaluate evidence and estimated exit costs without authorizing any sale."""

import httpx

from modules.M5_position_monitoring.approvals import sale_terms
from schemas.guardian_schema import Evidence


def evaluate_position(agent, evidence: Evidence):
    model = agent.config.model
    warning = None
    if model:
        try:
            advice = agent._infer(evidence)
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            warning = "Local model unavailable or invalid output. Using technical rules."
            model = ""
    if not model:
        advice = agent._technical(evidence)
    qty = max(1, evidence.quantity // 2) if advice.recommendation == "PARTIAL_EXIT" else evidence.quantity
    terms = sale_terms(evidence.average, qty, advice.sellPrice)
    action = {"EXIT_RECOMMENDED": "SELL", "TRAILING_STOP": "HOLD", "SET_TARGET": "HOLD"}.get(
        advice.recommendation, advice.recommendation
    )
    return dict(
        **advice.model_dump(mode="json"),
        action=action,
        source=model or "Technical rules",
        warning=warning,
        targetPct=str(round((advice.sellPrice / evidence.average - 1) * 100, 2)),
        quantity=qty,
        expectedNet=terms["net"],
        estimatedFees=terms["fees"],
        observed=evidence.timestamp,
        indicators=evidence.indicators,
    )
