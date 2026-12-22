"""Daily research only. Intraday execution never consumes these observations."""
from datetime import datetime
from math import isfinite
from statistics import fmean
from uuid import uuid4
from fastapi import HTTPException
from app.trading.nse_session import IST,now_ist


def daily(symbol):
    import yfinance as yf
    data=yf.Ticker(symbol+".NS").history(period="2y",interval="1d",auto_adjust=True,timeout=10)
    today=now_ist().date()
    bars=[]
    for stamp,row in data.dropna(subset=["Open","High","Low","Close","Volume"]).iterrows():
        if stamp.date()>=today:
            continue
        bar={k.lower():float(row[k]) for k in ("Open","High","Low","Close","Volume")}
        if all(isfinite(v) for v in bar.values()) and min(bar["low"],bar["close"])>0:
            bars.append(dict(time=int(datetime.combine(stamp.date(),datetime.min.time(),IST).timestamp()),**bar))
    return bars


def report(desk,body):
    if body.symbol=="DEMO":
        raise HTTPException(422,"Choose an NSE stock with daily history")
    try:
        bars=daily(body.symbol)
    except Exception:
        raise HTTPException(503,"Daily Yahoo data unavailable") from None
    fast,slow=(20,50) if body.horizon=="SWING" else (50,200)
    if len(bars)<slow:
        raise HTTPException(422,f"At least {slow} completed daily bars required")
    closes=[b["close"] for b in bars]
    for i,b in enumerate(bars,1):
        for n,name in ((fast,"fast"),(slow,"slow")):
            if i>=n:
                b[name]=round(fmean(closes[i-n:i]),2)
    last=bars[-1]
    output=dict(horizon=body.horizon,source="Yahoo · adjusted daily",sample=len(bars),close=last["close"],
        quick=fast,slow=slow,quickMean=last["fast"],slowMean=last["slow"],
        trend="Above" if last["fast"]>last["slow"] else "Below" if last["fast"]<last["slow"] else "Equal",
        drawdownPct=round(100*(1-last["close"]/max(closes[-slow:])),2),
        asOf=datetime.fromtimestamp(last["time"],IST).date().isoformat())
    trace=body.journey or uuid4().hex
    with desk.paper.transaction() as db:
        db.event("research",None,trace,dict(module="M3",symbol=body.symbol,action="Daily horizon study",
            input=body.model_dump(mode="json"),provider="Yahoo",output=output))
    return dict(**output,bars=bars,correlation_id=trace)
