"""Deterministic paper entry checks. No broker permissions."""
from decimal import Decimal as D
from .strategy import TICK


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

# Paper estimates per side, expressed in basis points. These are configurable
# simulation assumptions, not a statement of any broker's actual fee schedule.
import os
from decimal import ROUND_CEILING, ROUND_FLOOR


def _costs():
    bps = [D(os.getenv("GUARDIAN_"+key+"_BPS",value)) for key,value in
           (("BROKERAGE","3"),("TAX","10"),("CHARGES","2"))]
    fixed = D(os.getenv("GUARDIAN_FIXED_INR","0"))
    if any(not v.is_finite() or v<0 for v in [*bps,fixed]) or sum(bps)>=10000:
        raise ValueError("Invalid Guardian cost estimates")
    return sum(bps)/10000,fixed


def tick(value,up=True):
    step = D("0.05")
    return (value/step).to_integral_value(rounding=ROUND_CEILING if up else ROUND_FLOOR)*step


def sale_terms(average,quantity,limit):
    """Round estimated charges up and proceeds down. Use the worst limit fill."""
    average,limit = D(str(average)),D(str(limit))
    if quantity<=0 or average<=0 or limit<=0:
        raise ValueError("Positive price, cost and quantity required")
    rate,fixed = _costs()
    fee = ((average+limit)*quantity*rate+fixed).quantize(D(".01"),rounding=ROUND_CEILING)
    net = ((limit-average)*quantity-fee).quantize(D(".01"),rounding=ROUND_FLOOR)
    floor = tick((average*(1+rate)+fixed/quantity)/(1-rate))
    rounded = ((average+floor)*quantity*rate+fixed).quantize(D(".01"),rounding=ROUND_CEILING)
    if (floor-average)*quantity < rounded:
        floor += D(".05")
    return dict(breakEven=str(floor),fees=str(fee),net=str(net),bps=str(rate*10000),fixed=str(fixed))


def validate_sale(average,available,quantity,limit,mark,approved=None):
    """This gate has no model input. A grant is for one specific loss floor and size."""
    if quantity<=0 or quantity>available:
        raise ValueError("Quantity exceeds reconciled availability")
    if limit!=tick(limit) or limit>mark:
        raise ValueError("Limit must be on a ₹0.05 tick and at or below the last mark")
    terms = sale_terms(average,quantity,limit)
    if D(terms["net"])<0 and not (approved and approved["quantity"]==quantity
            and D(approved["limit"])==limit and D(approved["net"])<=D(terms["net"])):
        raise PermissionError("Loss approval required")
    return terms
