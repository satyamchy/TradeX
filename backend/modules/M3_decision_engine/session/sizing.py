"""Long-only risk budget. Loss at the planned stop includes fees and adverse fills."""

from decimal import Decimal as D
from modules.M5_position_monitoring.approvals import tick, sale_terms
from modules.M3_decision_engine.session.entry import check
from utils.prices import price


def fill(mark, cfg, buy=False):
    slip = D(cfg["slippage"]) / 10000
    return tick(D(str(mark)) * (1 + slip if buy else 1 - slip), buy)


def size(cfg, daily, bar, distance, ready, cash):
    entry = fill(bar["close"], cfg, True)
    risk = max(price(distance), D(".05"))
    stop, target = entry - risk, entry + 2 * risk
    if stop <= 0 or fill(stop, cfg) <= 0:
        return None, "Invalid stop"
    budget = min(D(cfg["loss"]), D(cfg["dailyLimit"]) + D(daily["net"]))
    low, high = 0, min(100000, int(min(D(cfg["allocation"]), cash) / entry))
    while low < high:
        mid = (low + high + 1) // 2
        if -D(sale_terms(entry, mid, fill(stop, cfg))["net"]) <= budget:
            low = mid
        else:
            high = mid - 1
    if low < 1:
        return None, "No size fits remaining loss and exposure limits"
    state = dict(cfg, position=None, daily=daily["net"], count=daily["count"], cash=str(cash))
    reason = check(state, "BUY", entry, stop, target, low, ready)
    terms = dict(
        quantity=low,
        limit=str(entry),
        stop=str(stop),
        target=str(target),
        distance=str(risk),
        risk=str(-D(sale_terms(entry, low, fill(stop, cfg))["net"])),
    )
    if not reason and D(sale_terms(entry, low, fill(target, cfg))["net"]) <= 0:
        reason = "Target does not cover estimated costs"
    return terms, reason
