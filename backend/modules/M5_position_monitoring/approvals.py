from decimal import Decimal as D

# Paper estimates per side, expressed in basis points. These are configurable
# simulation assumptions, not a statement of any broker's actual fee schedule.
from config.settings import guardian_costs
from decimal import ROUND_CEILING, ROUND_FLOOR


def _costs():
    rates, charge = guardian_costs()
    bps = [D(rate) for rate in rates]
    fixed = D(charge)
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
