"""Combine modular activity features and confirmed trading results."""
from collections import defaultdict
import sqlite3
from models.activity_report import features_for_owner
from .performance import evaluate


def performance(store, sessions, owner, mode, min_samples):
    features = defaultdict(lambda: defaultdict(set))
    available = True
    try:
        with store.reader() as db:
            rows = features_for_owner(db, owner)
            for correlation, dimension, name in rows:
                features[correlation][dimension].add(name)
    except (sqlite3.Error, AttributeError):
        available = False
    with sessions() as session:
        report = evaluate(session, owner, mode, features, min_samples)
    return {**report, "feature_history_available": available}


def paper_session_report(db, state):
    """Record once per session day, including when a session is replaced."""
    agent = state.get("autopilot") or {}
    day = agent.get("sessionDay")
    if not day:
        return
    if agent.get("report", {}).get("day") == day:
        return
    daily = state["daily"] if state["daily"]["day"] == day else {"count": 0, "net": "0"}
    summary = {
        "day": day,
        "entries": daily["count"],
        "net": daily["net"],
        "unresolved": bool(state["position"] or state["pending"]),
    }
    from models.trading_session import audit
    audit(db, state, "Summary", "Paper session reconciliation", summary=summary)
    agent["report"] = summary
    db.event("autopilot", "NSE", state["id"], dict(module="M6", action="Paper daily report", **summary))
