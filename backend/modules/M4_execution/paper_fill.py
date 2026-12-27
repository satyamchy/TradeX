"""Atomic wallet updates after Guardian validates a paper sale."""
from decimal import Decimal as D
from models import wallet as wallet_repository
from utils.nse_session import now_ist


def apply_guardian_fill(db, row, quantity, limit, terms):
    if row.get("wallet"):
        name = row["wallet"]
        s = db.wallet(name)
        pos = s["position"]
        if (not pos or pos["side"]!="BUY" or pos["trace"]!=row["id"] or
                pos["quantity"]!=row["quantity"] or s["mark"]!=row["price"]):
            raise ValueError("Position changed. Refresh before selling")
        pnl = D(terms["net"])
        s["cash"] = str(D(s["cash"])+pnl)
        s["daily"] = str(D(s["daily"])+pnl)
        pos["quantity"] -= quantity
        pos.pop("lossRequest",None)
        if pos["quantity"]==0:
            s["position"] = None
        s["message"] = "Guardian paper LIMIT filled"
        db.save_wallet(name,s)
        event = dict(at=now_ist().isoformat(),symbol=s["symbol"],trace=pos["trace"],
                     module="M5",action=s["message"],quantity=quantity,price=str(limit),
                     strategy=pos["strategy"],pnl=str(pnl),fees=terms["fees"])
        if pos.get("journey_id"):
            event["journey_id"] = pos["journey_id"]
            wallet_repository.record(db,pos["journey_id"],event,s["position"])
        db.event("paper",name,pos["trace"],event)
    return terms



def command_fill(intent):
    """Confirm the command desk's already slippage-adjusted simulated limit."""
    amount = D(intent["limit"])
    if not amount.is_finite() or amount<=0 or intent["quantity"]<1:
        raise ValueError("Invalid paper fill")
    return amount
