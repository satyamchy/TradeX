"""Compute shared studies once per symbol. No resampling or filling missing prices."""
from collections import defaultdict
from datetime import timedelta
from math import isfinite
from statistics import fmean

from modules.M2_tradingagents.analysis.market import studies
from utils.nse_session import ist


def sessions(raw, minutes, now):
    days = defaultdict(list)
    for item in sorted(raw,key=lambda b:b["time"]):
        t = ist(item["time"])
        slot = t.hour*60+t.minute-555
        if (t.weekday()>=5 or slot<0 or slot%minutes or slot+minutes>375
                or t.second or item["time"]+60*minutes>now.timestamp()):
            continue
        o,h,l,c,v = (item[k] for k in ("open","high","low","close","volume"))
        if not all(map(isfinite,(o,h,l,c,v))) or not (0<l<=min(o,c)<=max(o,c)<=h and v>=0):
            continue
        days[t.date()].append(item.copy())
    if len(days)<2:
        raise ValueError("Insufficient completed sessions")
    return list(days.values())


def freshness(end, now, minutes):
    expected = now.date()
    if now.hour*60+now.minute < 555+minutes:
        expected -= timedelta(days=1)
    while expected.weekday()>=5:
        expected -= timedelta(days=1)
    if end.date()!=expected:
        return "Stale"
    if expected!=now.date() or now.hour*60+now.minute>=930:
        return "Prior close" if end.hour*60+end.minute==930 else "Stale"
    return "Delayed / unverified" if (now-end).total_seconds()<=(minutes+15)*60 else "Stale"


def complete(rows, count, minutes):
    return len(rows)>=count and all(
        ist(b["time"]).hour*60+ist(b["time"]).minute==555+i*minutes
        for i,b in enumerate(rows[:count]))


def describe(raw, minutes, now, *, studied=False):
    days = sessions(raw,minutes,now)
    current = days[-1]
    n = len(current)
    if not complete(current,n,minutes) or not complete(days[-2],375//minutes,minutes):
        raise ValueError("Missing or duplicate bars in latest or previous session")
    baseline = [sum(b["volume"] for b in d[:n]) for d in days[:-1][-20:] if complete(d,n,minutes)]
    if len(baseline)<3 or fmean(baseline)<=0:
        raise ValueError("Need three comparable volume sessions")
    history = [b for d in days for b in d]
    if len(history)<50:
        raise ValueError("Insufficient indicator history")
    bars = history if studied else studies(history[-max(300,n+375//minutes):])
    b = bars[-1]
    p = b["close"]
    end = ist(b["time"]+60*minutes)
    volume = sum(x["volume"] for x in current)
    prices = [x["close"] for x in history]
    def ema(period):
        if len(prices)<period:
            return None
        value = prices[0]
        for close in prices[1:]:
            value += 2*(close-value)/(period+1)
        return value
    if not b["vwap"] or not b.get("previousClose"):
        raise ValueError("VWAP or prior close unavailable")
    extra = {k:b.get(k) for k in ("atr","macd","upper","lower","supertrend","trend",
             "support","resistance","rangeHigh","rangeLow","previousOpen","previousHigh",
             "previousLow","previousClose","shortSma","longSma")}
    change = 100*(p/b["previousClose"]-1)
    opening = 15//minutes
    closes = [day[-1]["close"] for day in days[:-1]
              if len(day)==375//minutes and complete(day,375//minutes,minutes)]
    def daily_mean(period):
        return fmean(closes[-period:]) if len(closes)>=period else None
    return dict(dailySma5=daily_mean(5),dailySma10=daily_mean(10),gap=100*(current[0]["open"]/b["previousClose"]-1),
                orb=n>opening and p>max(x["high"] for x in current[:opening]),
                retest=bars[-2].get("resistance") is not None and bars[-2]["close"]>bars[-2]["resistance"]>=b["low"] and p>bars[-2]["resistance"],
                price=p,change=change,volume=volume,averageVolume=fmean(baseline),
                comparableDays=len(baseline),relativeVolume=volume/fmean(baseline),
                turnover=sum(x["close"]*x["volume"] for x in current),
                dayOpen=current[0]["open"],dayHigh=max(x["high"] for x in current),
                dayLow=min(x["low"] for x in current),rsi=b["rsi"],vwap=b["vwap"],
                ema9=b["fast"],ema21=b["slow"],ema50=ema(50),ema200=ema(200),
                sma50=fmean(prices[-50:]),breakout=p>max(b["resistance"],b["previousHigh"]),
                timestamp=end.isoformat(),freshness=freshness(end,now,minutes),**extra),bars[-100:]


def benchmark(raw, minutes, now):
    days = sessions(raw,minutes,now)
    if not complete(days[-2],375//minutes,minutes):
        return {}
    return {ist(b["time"]+minutes*60).isoformat():100*(b["close"]/days[-2][-1]["close"]-1)
            for b in days[-1]}
