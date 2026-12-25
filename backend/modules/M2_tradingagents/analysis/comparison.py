"""Read-only intraday strategy selection. No order authority."""
from uuid import uuid4
from time import perf_counter
from modules.M2_tradingagents.analysis.rules import RULES
from modules.M2_tradingagents.analysis.strategy import signal, backtest


def compare(desk,q,data,flags):
    start=perf_counter()
    bars=data["bars"]
    bar=bars[-1]
    regime="trending" if abs(bar["fast"]-bar["slow"])>bar["atr"] else "sideways"
    atr_pct=round(100*bar["atr"]/max(bar["close"],0.01),3)
    rows=[]
    for name in RULES:
        if not flags.get(name,True):
            continue
        params=q.model_copy(update={"strategy":name,"atr_multiplier":desk.paper.atr(name)})
        sig=signal(params,bars,len(bars)-1)
        perf=backtest(params,data)
        n=len(perf["trades"])
        expectancy=round(float(perf["net"])/n,3) if n else 0
        fit=(name in ("RSI","Bollinger"))==(regime=="sideways")
        score=expectancy*(1+0.15*fit+0.1*(name=="Volume" and bool(bar.get("spike"))))
        reason=("No current entry" if not sig["entry"] else "Under five trades" if n<5 else
                "Non-positive expectancy" if expectancy<=0 else sig["reason"])
        rows.append(dict(strategy=name,side=sig["side"],trades=n,wins=perf["wins"],net=perf["net"],
                         expectancy=expectancy,reason=reason,score=round(score,4) if n>=5 and sig["entry"] and expectancy>0 else 0))
    rows.sort(key=lambda x:x["score"],reverse=True)
    selected=rows[0]["strategy"] if rows and rows[0]["score"]>0 else "NO_TRADE"
    trace=q.journey or uuid4().hex
    output=dict(selected=selected,rows=rows,regime=regime,atrPercent=atr_pct,volumeSpike=bool(bar.get("spike")),
                reason="Highest positive expectancy with a current signal and at least five trades. Regime match adds 15%, volume spike adds 10% to Volume." if selected!="NO_TRADE" else "No enabled rule with a current entry, five trades and positive expectancy.")
    with desk.paper.transaction() as db:
        db.event("research",None,trace,dict(module="M3",agent="StrategySelectorAgent",symbol=q.symbol,
            action="Strategy comparison",decision_id=uuid4().hex,input=q.model_dump(mode="json"),output=output,
            ms=round((perf_counter()-start)*1000),provider=data["source"]))
    return {**output,"correlation_id":trace,"source":data["source"],"fetchedAt":data.get("fetchedAt")}
