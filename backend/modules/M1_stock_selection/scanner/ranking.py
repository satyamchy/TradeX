"""Bullish research screen. Scores measure fit to the profile, never probability."""
from statistics import fmean


def clip(x):
    return min(1,max(0,x))


def score(r, weights):
    """Each factor contributes weight × clipped [0,1] fit.
    Volume saturates at 3× normal, momentum at +3%, trend at a 1 ATR EMA spread.
    Breakout uses only price structure. Liquidity saturates at INR 100 million.
    Sector uses peer excess over Nifty (+2pp cap). Relative strength uses residual
    return vs peers when available to avoid counting the sector move twice.
    Missing comparisons earn zero points. No reweighting for missing inputs.
    """
    sector,nifty = r["sectorChange"],r["nifty"]
    factors = dict(volume=clip((r["relativeVolume"]-1)/2),momentum=clip(r["change"]/3),
                   trend=clip((r["ema9"]-r["ema21"])/r["atr"]) if r["atr"] else 0,
                   breakout=int(r["breakout"]),liquidity=clip(r["turnover"]/1e8),
                   sector=clip((sector-nifty)/2) if None not in (sector,nifty) else 0,
                   relative=clip((r["change"]-(sector if sector is not None else nifty))/2)
                   if nifty is not None else 0)
    if "news" in weights:
        factors["news"] = int(bool(r.get("news")))
    if "fundamentals" in weights:
        factors["fundamentals"] = int((r.get("eps") or 0)>0)
    if "market" in weights:
        factors["market"] = clip((nifty or 0)/2)
    return {k:round(value*weights[k],2) for k,value in factors.items()}


def momentum(r,q):
    return {"Daily change":q.minChange<=r["change"]<=q.maxChange,
            "RSI range":q.minRsi<=r["rsi"]<=q.maxRsi,
            "Above VWAP":not q.aboveVwap or r["price"]>r["vwap"],
            "EMA 9 above 21":not q.bullish or r["ema9"]>r["ema21"],
            "Sector leads Nifty":not q.strongSector or r["sectorChange"] is None
            or r["nifty"] is None or r["sectorChange"]>r["nifty"]}


def unusual(r,q):
    return {"Same-time volume":r["relativeVolume"]>q.minVolume}


def rank(rows,q,benchmark):
    valid = [r for r in rows if "price" in r]
    for r in valid:
        peers = [x["change"] for x in valid if r["sector"] and x is not r and
                 x["sector"]==r["sector"] and x["timestamp"]==r["timestamp"]]
        nifty = benchmark.get(r["timestamp"])
        r.update(sectorChange=fmean(peers) if len(peers)>=2 else None,nifty=nifty,
                 relativeStrength=r["change"]-nifty if nifty is not None else None)
        points = score(r,q.weights)
        total = round(sum(points.values()),2)
        r["priority"] = "P1" if total>=q.p1 else "P2" if total>=q.p2 else "P3"
        common = {"Minimum affordable":r.get("affordability")!="INSUFFICIENT","Session current":r["freshness"]!="Stale",
                  "Price range":r["price"]>q.minPrice and (q.maxPrice is None or r["price"]<=q.maxPrice),
                  "Relative volume":r["relativeVolume"]>q.minVolume,
                  "Turnover":r["turnover"]>=q.minTurnover,"Minimum score":total>=q.minScore}
        if q.minEps is not None:
            common["EPS available and above floor"] = r.get("eps") is not None and r["eps"]>=q.minEps
        if q.maxSpreadPct is not None:
            common["Spread available and within limit"] = r.get("spreadPct") is not None and r["spreadPct"]<=q.maxSpreadPct
        if q.horizon!="INTRADAY":
            period = 5 if q.horizon=="SWING" else 10
            average = r.get(f"dailySma{period}")
            common[f"Above {period} completed sessions SMA"] = average is not None and r["price"]>average
        checks = {}
        if q.news:
            checks["Event participation"] = {"Relevant headline":bool(r.get("news")),"Positive movement":r["change"]>0}
        if q.marketLeaders:
            checks["Market leaders"] = {"Leading sector":nifty is not None and r["sectorChange"] is not None
                and r["change"]>r["sectorChange"]>nifty}
        if q.openingRange:
            checks["Opening range"] = {"Above first 15 minutes":r.get("orb",False)}
        if q.retest:
            checks["Retest"] = {"Held prior breakout":r.get("retest",False)}
        if q.momentum:
            checks["Momentum"] = momentum(r,q)
        if q.unusual:
            checks["Unusual volume"] = unusual(r,q)
        if q.longTrend:
            checks["EMA 50 > 200"] = {"EMA 50 above 200": (
                r.get("ema50") is not None and r.get("ema200") is not None
                and r["ema50"] > r["ema200"]
            )}
        if q.breakout:
            checks["Breakout"] = {"Above resistance and previous high": r["breakout"]}
        triggers = [k for k,v in checks.items() if all(v.values()) and common["Relative volume"]]
        failures = [k for k,v in common.items() if not v]
        if not triggers:
            failures += [k for group in checks.values() for k,v in group.items() if not v]
        manual = q.mode!="AUTOMATIC" and r["symbol"] in q.symbols
        eligible = manual and common["Session current"] and common["Minimum affordable"]
        reason = ", ".join(dict.fromkeys(failures)) if failures else " + ".join(triggers)
        r.update(score=total,breakdown=points,conditions={"Common":common,**checks},
                 scanners=triggers,manual=manual,qualifies=not failures,
                 selected=eligible,reason=("Manual · " if eligible else "")+reason)
    ordered = sorted(valid,key=lambda r:(-r["score"],r["symbol"]))
    picks = [r for r in ordered if r["qualifies"] and not r["manual"]][:q.limit]
    for r in ordered:
        if r in picks:
            r["selected"] = True
        elif r["qualifies"] and not r["manual"]:
            r["reason"] = "Outside top "+str(q.limit)
    ordered.sort(key=lambda r:not r["selected"])
    for i,r in enumerate(ordered,1):
        r["rank"] = i
    return ordered+[r for r in rows if "price" not in r]


def assess(row, wallet, q):
    """Estimate a minimum purchase using uncommitted NSE paper cash only."""
    from decimal import Decimal as D
    position = wallet.get("position")
    exposure = D(position["entry"])*position["quantity"] if position else D(0)
    free = max(D(0),D(wallet["cash"])-D(str(q.reserved)))
    budget = min(free*D(str(q.allocationPct))/100,D(wallet["allocation"]))
    if q.capitalLimit is not None:
        budget = min(budget,D(str(q.capitalLimit))-exposure)
    minimum = ((q.minQuantity+q.lotSize-1)//q.lotSize)*q.lotSize
    row["budget"] = float(max(0,budget))
    row["affordability"] = "AFFORDABLE" if D(str(row["price"]))*minimum<=budget else "INSUFFICIENT"


def discovery_result(r,q):
    from datetime import datetime,timedelta
    from schemas.m1_discovery_schema import StockDiscoveryResult
    methods = []
    if r["manual"] or q.universe=="Watchlist":
        methods.append("MANUAL")
    if r.get("news"):
        methods.append("NEWS")
    if "Market leaders" in r["scanners"]:
        methods.append("MARKET")
    if set(r["scanners"])-{"Market leaders","Event participation"}:
        methods.append("TECHNICAL")
    warnings = ["Lot size from profile"]
    if r.get("eps") is None:
        warnings.append("EPS unavailable")
    if r.get("spreadPct") is None:
        warnings.append("Spread unavailable")
    if not r.get("securityId"):
        warnings.append("Unresolved Dhan ID")
    if q.horizon!="INTRADAY" and r.get("dailySma5" if q.horizon=="SWING" else "dailySma10") is None:
        warnings.append("Insufficient completed daily sessions")
    if r["nifty"] is None or r["sectorChange"] is None:
        warnings.append("Incomplete market or peer comparison")
    if q.analysisMode=="DIRECT_STRATEGY":
        warnings.append("No validated M3 signal. Using M2 technical validation.")
    if r.get("news"):
        warnings.append("Check event status, conflicting reports and business exposure in M2")
    end = datetime.fromisoformat(r["timestamp"])
    expiry = end+timedelta(minutes=q.minutes+15)
    if r["freshness"]=="Prior close":
        expiry = (end+timedelta(days=3 if end.weekday()==4 else 1)).replace(hour=9,minute=15)+timedelta(minutes=q.minutes)
    def subset(keys):
        return {k:r.get(k) for k in keys.split()}
    return StockDiscoveryResult(
        discovery_id=r["scanId"]+":"+r["symbol"],scan_id=r["scanId"],correlation_id=r["scanId"],
        symbol=r["symbol"],exchange=r["exchange"],security_id=str(r["securityId"]) if r.get("securityId") else None,
        trading_horizon=q.horizon,discovery_methods=methods,matched_strategies=r["scanners"],
        selection_score=r["score"],priority=r["priority"],score_breakdown=r["breakdown"],selection_reason=r["reason"],
        market_snapshot=subset("company comparableDays averageVolume dayOpen dayHigh dayLow provider price change volume relativeVolume turnover gap minutes spreadPct eps"),
        technical_indicators=subset("trend supertrend previousHigh previousLow previousOpen previousClose rangeHigh rangeLow upper lower shortSma longSma ema9 ema21 ema50 ema200 sma50 dailySma5 dailySma10 vwap rsi macd support resistance atr breakout orb retest"),
        sector_context=subset("sector sectorChange nifty relativeStrength"),news_evidence=r.get("news",[]),
        affordability_status=r["affordability"],data_timestamp=r["timestamp"],expiry=expiry.isoformat(),
        recommended_analysis_mode=q.analysisMode if q.analysisMode in ("AI_ASSISTED","DEEP_RESEARCH") else "TECHNICAL",
        warnings=warnings).model_dump()
