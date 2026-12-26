from schemas.common_schema import AnalysisDirection


def technical_report(r):
    bullish = r["ema9"]>r["ema21"] and r["price"]>r["vwap"] and r["trend"]==1
    bearish = r["ema9"]<r["ema21"] and r["price"]<r["vwap"] and r["trend"]==-1
    direction = AnalysisDirection.BULLISH if bullish else AnalysisDirection.BEARISH if bearish else AnalysisDirection.NEUTRAL
    spread = 100*(r["price"]/r["vwap"]-1)
    reports = {
        "market":f"{r['symbol']} · {r['minutes']}m · {r['timestamp']} · {r['freshness']}. "
                 f"Close {spread:+.2f}% vs VWAP. EMA spread ₹{r['ema9']-r['ema21']:.2f}. "
                 f"Supertrend {'up' if r['trend']==1 else 'down'}. Direction needs all three to agree.",
        "participation":f"Volume {r['relativeVolume']:.2f}× the same-time average of {r['comparableDays']} sessions. "
                        f"RSI {r['rsi']:.1f}. ATR ₹{r['atr']:.2f}.",
        "structure":f"Prior 20-bar support ₹{r['support']:.2f}, resistance ₹{r['resistance']:.2f}. "
                    f"Previous session range ₹{r['previousLow']:.2f}–₹{r['previousHigh']:.2f}.",
        "scope":"Intraday technical validation only. Check daily trend separately." if r["horizon"]!="INTRADAY"
                else "Research snapshot only. Recheck freshness before further review."
    }
    return direction.value,reports
