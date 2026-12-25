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

