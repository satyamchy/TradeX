"""Daily research only. Intraday execution never consumes these observations."""
from datetime import datetime, timedelta
from statistics import fmean
from uuid import uuid4
from fastapi import HTTPException
from app.trading.nse_session import IST,now_ist


def daily(desk, body):
    end = now_ist().date()
    return desk.market.history.read(body.symbol, end-timedelta(days=730), end, 1440,
        mode=body.source, exchange=body.exchange, refresh=body.refresh)


def report(desk,body):
    if body.symbol=="DEMO":
        raise HTTPException(422,"Choose an NSE stock with daily history")
    try:
        result=daily(desk,body)
        bars=result["bars"]
    except PermissionError as exc:
        raise HTTPException(403,str(exc)) from None
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from None
    except Exception:
        raise HTTPException(503,"Daily data unavailable") from None
    fast,slow=(20,50) if body.horizon=="SWING" else (50,200)
    if len(bars)<slow:
        raise HTTPException(422,f"At least {slow} completed daily bars required")
    closes=[b["close"] for b in bars]
    for i,b in enumerate(bars,1):
        for n,name in ((fast,"fast"),(slow,"slow")):
            if i>=n:
                b[name]=round(fmean(closes[i-n:i]),2)
    last=bars[-1]
    output=dict(horizon=body.horizon,source=result["source"],fetchedAt=result["fetchedAt"],sample=len(bars),close=last["close"],
        quick=fast,slow=slow,quickMean=last["fast"],slowMean=last["slow"],
        trend="Above" if last["fast"]>last["slow"] else "Below" if last["fast"]<last["slow"] else "Equal",
        drawdownPct=round(100*(1-last["close"]/max(closes[-slow:])),2),
        asOf=datetime.fromtimestamp(last["time"],IST).date().isoformat())
    trace=body.journey or uuid4().hex
    with desk.paper.transaction() as db:
        db.event("research",None,trace,dict(module="M3",symbol=body.symbol,action="Daily horizon study",
            input=body.model_dump(mode="json"),provider=result["source"],output=output))
    return dict(**output,bars=bars,correlation_id=trace)
