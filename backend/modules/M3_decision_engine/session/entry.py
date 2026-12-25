"""Deterministic paper entry checks. No broker permissions."""
from decimal import Decimal as D
from utils.prices import TICK


def check(state, side, entry, stop, target, quantity, ready):
    if not ready:
        return "Missing, stale or out-of-session market data"
    if state["position"]:
        return "Duplicate position or open position limit"
    if side not in ("BUY","SELL") or quantity < 1:
        return "Invalid direction or quantity"
    if any(x <= 0 or x % TICK for x in (entry,stop,target)):
        return "Invalid price or tick size"
    if not (stop < entry < target if side=="BUY" else target < entry < stop):
        return "Invalid stop or target direction"
    risk = abs(entry-stop)
    if abs(target-entry) < risk*D("1.5"):
        return "Reward must be at least 1.5 times risk"
    if quantity*entry > D(state["cash"]):
        return "Insufficient paper margin"
    if quantity*entry > D(state["allocation"]):
        return "Allocation limit"
    if risk*quantity > D(state["loss"]):
        return "Trade risk limit"
    if D(state["daily"]) - risk*quantity < -D(state["dailyLimit"]):
        return "Daily loss limit"
    if state["count"] >= state["limit"]:
        return "Daily trade limit"
    return None

