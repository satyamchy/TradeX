"""Read confirmed entry/exit fills. No broker or analysis provider dependencies."""

from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

from sqlalchemy import func, select

from modules.M2_tradingagents.analysis.models import AnalysisRunRecord as Analysis
from modules.M3_decision_engine.models import DecisionRecord as Decision, OrderIntentRecord as Intent
from modules.M4_execution.models import ExecutionOrderRecord as Order
from .events import label


def value(column, name):
    return func.json_extract(column, "$." + name)


def fill_query(owner, mode):
    return (select(Order.filled_quantity, Order.average_fill_price, Order.updated_at,
                   Order.tradeai_order_id, Intent.order_intent_id, Decision.analysis_id, Decision.strategy_key,
                   value(Intent.intent_json, "position_id").label("position"),
                   value(Intent.intent_json, "side").label("side"),
                   value(Intent.intent_json, "reference_price").label("reference"),
                   value(Intent.intent_json, "stop_loss").label("stop"),
                   value(Intent.intent_json, "target").label("target"),
                   value(Analysis.result_json, "quick_model").label("quick"),
                   value(Analysis.result_json, "deep_model").label("deep"),
                   value(Analysis.result_json, "confidence_score").label("confidence"))
            .select_from(Order).join(Intent, Order.order_intent_id == Intent.order_intent_id)
            .join(Decision, Intent.decision_id == Decision.decision_id)
            .outerjoin(Analysis, Analysis.analysis_id == Decision.analysis_id)
            .where(Order.owner_id == owner, Intent.owner_id == owner, Decision.owner_id == owner,
                   Order.execution_mode == mode, Order.filled_quantity > 0)
            .order_by(Order.updated_at, Order.tradeai_order_id))


def number(raw):
    try:
        parsed = Decimal(str(raw))
        return parsed if parsed.is_finite() else None
    except (InvalidOperation, ValueError):
        return None


def rounded(raw):
    return round(float(raw), 4) if raw is not None else None


def confidence_range(raw):
    score = number(raw)
    if score is None or not 0 <= score <= 100:
        return "unknown"
    return ("0-24", "25-49", "50-74", "75-100")[min(int(score // 25), 3)]


@dataclass
class Metrics:
    exits: list = field(default_factory=list)
    wins: int = 0
    losses: int = 0
    closed: int = 0
    profits: Decimal = Decimal(0)
    gross_losses: Decimal = Decimal(0)
    planned: list = field(default_factory=list)

    def add(self, cashflows, closed, rr):
        self.exits.extend(cashflows)
        if rr is not None:
            self.planned.append(rr)
        if closed:
            self.closed += 1
            pnl = sum(item[2] for item in cashflows)
            self.wins += pnl > 0
            self.losses += pnl < 0
            self.profits += max(0, pnl)
            self.gross_losses += max(0, -pnl)

    def summary(self):
        equity = peak = drawdown = Decimal(0)
        for _, _, pnl in sorted(self.exits):
            equity += pnl
            peak = max(peak, equity)
            drawdown = max(drawdown, peak - equity)
        return dict(realized_pnl=rounded(equity), closed_positions=self.closed, wins=self.wins,
                    losses=self.losses, breakeven=self.closed - self.wins - self.losses,
                    win_rate_pct=rounded(Decimal(100) * self.wins / self.closed) if self.closed else None,
                    profit_factor=rounded(self.profits / self.gross_losses) if self.gross_losses else None,
                    maximum_drawdown=rounded(drawdown),
                    mean_planned_reward_to_risk=rounded(sum(self.planned) / len(self.planned)) if self.planned else None)


def evaluate(session, owner, mode, features, min_samples):
    positions = defaultdict(list)
    excluded_fills = 0
    for row in session.execute(fill_query(owner, mode)):
        if row.position:
            positions[row.position].append(row)
        else:
            excluded_fills += 1
    overall = Metrics()
    groups = {key: defaultdict(Metrics) for key in ("strategy", "indicator", "model", "confidence")}
    excluded_positions = 0
    for rows in positions.values():
        entries = [r for r in rows if r.side == "BUY"]
        exits = [r for r in rows if r.side == "SELL"]
        if (len(entries) != 1 or len(entries) + len(exits) != len(rows)
                or any((number(r.average_fill_price) or 0) <= 0 for r in rows)):
            excluded_positions += 1
            continue
        entry = entries[0]
        sold = sum(r.filled_quantity for r in exits)
        if sold > entry.filled_quantity:
            excluded_positions += 1
            continue
        entry_price = number(entry.average_fill_price)
        cashflows = [(r.updated_at, r.tradeai_order_id, (number(r.average_fill_price) - entry_price) * r.filled_quantity)
                     for r in exits]
        reference, stop, target = (number(n) for n in (entry.reference, entry.stop, entry.target))
        rr = ((target - reference) / (reference - stop)
              if None not in (reference, stop, target) and stop < reference < target else None)
        closed = sold == entry.filled_quantity
        overall.add(cashflows, closed, rr)
        observed = features.get(entry.analysis_id, {})
        models = observed.get("model") or sorted({name for item in (entry.quick, entry.deep) if (name := label(item))})
        dimensions = {"strategy": [label(entry.strategy_key) or "unknown"],
                      "model": models or ["unknown"],
                      "indicator": observed.get("indicator") or ["unknown"],
                      "confidence": [confidence_range(entry.confidence)]}
        for dimension, names in dimensions.items():
            for name in names:
                groups[dimension][name].add(cashflows, closed, rr)
    comparisons = {dim: {name: metric.summary() for name, metric in sorted(by_name.items())}
                   for dim, by_name in groups.items()}
    patterns = []
    for dim, by_name in groups.items():
        for name, metric in by_name.items():
            if name == "unknown" or metric.closed < min_samples:
                continue
            net = metric.profits - metric.gross_losses
            patterns.append(dict(dimension=dim, value=name, closed_positions=metric.closed,
                                 outcome="profitable" if net > 0 else "unprofitable" if net < 0 else "breakeven",
                                 closed_pnl=rounded(net), wins=metric.wins, losses=metric.losses))
    return dict(execution_mode=mode, overall=overall.summary(), comparisons=comparisons,
                patterns=patterns, minimum_pattern_sample=min_samples, excluded_positions=excluded_positions,
                fills_without_position_id=excluded_fills)
