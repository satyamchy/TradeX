"""Completed-bar strategy signals. Prices are rounded to the configured paper tick."""
from decimal import Decimal as D, ROUND_HALF_UP
from datetime import datetime
from .rules import RULES
from app.trading.nse_session import IST

TICK = D("0.05")


def price(x):
    return (D(str(x))/TICK).quantize(D(1), rounding=ROUND_HALF_UP)*TICK


def ist(stamp):
    return datetime.fromtimestamp(stamp, IST)


def signal(q, bars, i):
    b = bars[i]
    side, reason = "NO_TRADE", "Waiting for warm-up"
    rule, text = RULES[q.strategy]
    warmup = q.slow if q.strategy=="EMA" else 30
    if i >= warmup:
        last = bars[i-1]
        side, reason = "NO_TRADE", "Entry conditions not met"
        if b["time"]-last["time"] != q.minutes*60:
            reason = "Session boundary or missing candle"
        elif (direction:=rule(last,b)) > 0:
            side, reason = "BUY", text+" · bullish"
        elif direction < 0:
            side, reason = "SELL", text+" · bearish"
    entry = price(b["close"])
    risk = max(TICK,price(D(str(b["atr"]))*D(str(getattr(q,"atr_multiplier",1))))) * (1 if side=="BUY" else -1)
    return dict(symbol=q.symbol, strategy=f"EMA {q.fast}/{q.slow} v1" if q.strategy=="EMA" else q.strategy+" v1", minutes=q.minutes,
                side=side, reason=reason, timestamp=ist(b["time"]+q.minutes*60).isoformat(),
                reference=b["close"], entry=str(entry) if side!="NO_TRADE" else None,
                stop=str(entry-risk) if side!="NO_TRADE" else None,
                target=str(entry+2*risk) if side!="NO_TRADE" else None,
                indicators={k:round(v,4) for k,v in b.items() if v is not None and k not in ("time","open","high","low","close")},
                fast=round(b["fast"],4), slow=round(b["slow"],4), atr=round(b["atr"],4))


def evaluate(q, data):
    bars = data["bars"]
    history = []
    for i in range(len(bars)):
        latest = signal(q,bars,i)
        if latest["side"] != "NO_TRADE":
            history.append(latest)
    return dict(source=data["source"], latest=latest, history=history[::-1])


def backtest(q, data):
    bars = data["bars"]
    equity, trades, position = q.capital, [], None
    for i,b in enumerate(bars):
        current = ist(b["time"])
        opening = price(b["open"])
        if i and bars[i-1]["time"]+q.minutes*60 == b["time"]:
            s = signal(q,bars,i-1)
            if position is None and s["entry"] and current.strftime("%H:%M") < "14:45" and opening+q.cost <= equity:
                direction = 1 if s["side"]=="BUY" else -1
                stop, target = D(s["stop"]), D(s["target"])
                if min(stop,target) > 0 and min(stop,target)<opening<max(stop,target):
                    position = dict(side=s["side"], entered=current.isoformat(), entry=str(opening))
                    entry = opening
        if not position:
            continue
        low, high = D(str(b["low"])), D(str(b["high"]))
        last = i+1==len(bars) or bars[i+1]["time"] != b["time"]+q.minutes*60
        if current.strftime("%H:%M") >= "15:15":
            out, why = opening, "Square off"
        elif low<=stop if direction==1 else high>=stop:
            out, why = (min(opening,stop) if direction==1 else max(opening,stop)), "Stop"
        elif high>=target if direction==1 else low<=target:
            out, why = target, "Target"
        elif last:
            out, why = price(b["close"]), "End of data"
        else:
            continue
        net = direction*(out-entry)-q.cost
        equity += net
        trades.append(dict(**position, exitBar=current.isoformat(), exit=str(out), reason=why,
                           pnl=str(net), equity=str(equity), time=b["time"]))
        position = None
    return dict(source=data["source"],trades=trades,capital=str(equity),net=str(equity-q.capital),
                costs=str(len(trades)*q.cost), wins=sum(D(t["pnl"])>0 for t in trades))

