from decimal import Decimal as D
from uuid import uuid4
from modules.M5_position_monitoring.approvals import sale_terms
from utils.nse_session import ist
from utils.prices import price
from modules.M5_position_monitoring.guardian.service import GuardianService
from modules.M3_decision_engine.session.sizing import fill


class Observation:
    """M5 returns a candidate. The durable order claim runs after approval."""

    def record_trigger(self, **kwargs):
        return uuid4(), True


def monitor(pos, bar, cfg, daily, force=None):
    end = ist(bar["time"] + 300)
    mark = price(bar["close"])
    target, stop = D(pos["target"]), D(pos["stop"])
    row = dict(id=pos["journey_id"], symbol=pos["symbol"], available=pos["quantity"], average=pos["entry"],
               purchase_reason=pos.get("purchase_reason"),assessment=pos.get("assessment"))
    check = GuardianService.evaluate_mark(Observation(), row, end, mark, stop, target, bar["time"])
    reason = force or check.trigger_reason
    if not reason and (end.strftime("%H:%M") >= "15:15" or str(end.date()) != pos["day"]):
        reason = "Square off"
    if not reason and cfg["trailing"]:
        pos["stop"] = str(max(stop, mark - D(pos["distance"])))
    limit = fill(mark, cfg)
    terms = sale_terms(pos["entry"], pos["quantity"], limit)
    pos.update(mark=str(mark), unrealized=terms["net"])
    if D(daily["net"]) + D(terms["net"]) <= -D(cfg["dailyLimit"]):
        reason = "Daily loss limit"
    if reason:
        return dict(
            symbol=pos["symbol"],
            journey_id=pos["journey_id"],
            side="SELL",
            limit=str(limit),
            quantity=pos["quantity"],
            reason=reason,
            **terms,
        )
