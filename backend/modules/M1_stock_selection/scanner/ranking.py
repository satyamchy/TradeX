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
        common = {"Session current":r["freshness"]!="Stale",
                  "Price range":r["price"]>q.minPrice and (q.maxPrice is None or r["price"]<=q.maxPrice),
                  "Relative volume":r["relativeVolume"]>q.minVolume,
                  "Turnover":r["turnover"]>=q.minTurnover,"Minimum score":total>=q.minScore}
        checks = {}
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
        eligible = manual and common["Session current"]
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
