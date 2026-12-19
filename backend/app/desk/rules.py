"""All rules use two completed bars and causal indicators."""
from datetime import datetime
from app.trading.nse_session import IST


def enrich(bars):
    session, previous, day = [], None, None
    upper = lower = None
    trend = 1
    for i,b in enumerate(bars):
        t = datetime.fromtimestamp(b["time"],IST)
        if session and t.date()!=day:
            previous = dict(previousHigh=max(x["high"] for x in session),
                            previousLow=min(x["low"] for x in session),
                            previousClose=session[-1]["close"],previousOpen=session[0]["open"])
            session = []
        day = t.date()
        if previous:
            b.update(previous)
        if session and t.hour*60+t.minute>=585 and session[0]["time"]==int(t.replace(hour=9,minute=15).timestamp()):
            opening = [x for x in session if x["time"]<session[0]["time"]+1800]
            b.update(rangeHigh=max(x["high"] for x in opening),rangeLow=min(x["low"] for x in opening))
        session.append(b)
        if i>=20:
            window=bars[i-20:i]
            b.update(resistance=max(x["high"] for x in window), support=min(x["low"] for x in window),
                     spike=b["volume"]>1.5*sum(x["volume"] for x in window)/20)
        middle=(b["high"]+b["low"])/2
        top,bottom=middle+3*b["atr"],middle-3*b["atr"]
        if i:
            prior=bars[i-1]["close"]
            if prior<=upper:
                top=min(top,upper)
            if prior>=lower:
                bottom=max(bottom,lower)
        upper,lower=top,bottom
        if trend==1 and b["close"]<lower:
            trend=-1
        elif trend==-1 and b["close"]>upper:
            trend=1
        b.update(trend=trend,supertrend=lower if trend==1 else upper)
    return bars


def cross(a,b):
    return 1 if a<=0<b else -1 if a>=0>b else 0


def ema(a,b):
    return cross(a["fast"]-a["slow"],b["fast"]-b["slow"])


def sma(a,b):
    return cross(a["shortSma"]-a["longSma"],b["shortSma"]-b["longSma"])


def vwap(a,b):
    if not b["vwap"] or not a["vwap"]:
        return 0
    line=b["vwap"]
    if a["close"]>a["vwap"] and b["low"]<=line<b["close"]:
        return 1
    if a["close"]<a["vwap"] and b["high"]>=line>b["close"]:
        return -1
    return 0


def breakout(a,b,hi,lo):
    if hi in b and a["close"]<=b[hi]<b["close"]:
        return 1
    if lo in b and a["close"]>=b[lo]>b["close"]:
        return -1
    return 0


def retest(a,b):
    if a["close"]>a["resistance"] and b["low"]<=a["resistance"]<b["close"]:
        return 1
    if a["close"]<a["support"] and b["high"]>=a["support"]>b["close"]:
        return -1
    return 0


def reversion(a,b):
    if a["close"]<a["lower"] and b["close"]>=b["lower"]:
        return 1
    if a["close"]>a["upper"] and b["close"]<=b["upper"]:
        return -1
    return 0


RULES = {
    "EMA": (ema,"Fast EMA crosses slow EMA"),
    "SMA": (sma,"6-bar SMA crosses 30-bar SMA"),
    "VWAP": (vwap,"Price tests session VWAP and closes back on the original side"),
    "Opening range": (lambda a,b:breakout(a,b,"rangeHigh","rangeLow"),"Close crosses the first 30 minutes’ high or low"),
    "Volume": (lambda a,b:breakout(a,b,"resistance","support") if b["spike"] else 0,"20-bar breakout on over 1.5× prior average volume"),
    "Retest": (retest,"Prior 20-bar breakout holds on the next bar’s retest"),
    "Previous day": (lambda a,b:breakout(a,b,"previousHigh","previousLow"),"Close crosses the prior observed session high or low"),
    "RSI": (lambda a,b: 1 if a["rsi"]<=30<b["rsi"] else -1 if a["rsi"]>=70>b["rsi"] else 0,"14-bar RSI returns above 30 or below 70"),
    "Bollinger": (reversion,"Price closes back inside the 20-bar two-deviation bands"),
    "Supertrend": (lambda a,b:(b["trend"]-a["trend"])//2,"Trend flips across the 3× ATR trailing band"),
}

