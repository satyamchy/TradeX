"""One pass through discovery factors, local M2 research and the risk gate."""

from concurrent.futures import ThreadPoolExecutor
from modules.M2_tradingagents.analysis.technical import technical_report
from modules.M1_stock_selection.scanner.ranking import clip
from modules.M2_tradingagents.analysis.strategy import signal
from utils.nse_session import ist
from schemas.market_schema import Query
from modules.M1_stock_selection.factors import snapshot
from modules.M3_decision_engine.session.sizing import size

pool = ThreadPoolExecutor(max_workers=6, thread_name_prefix="desk-factor")


def evaluate(symbol, bars, cfg, daily, breadth, cash, multiplier=1):
    row = snapshot(symbol, bars)
    last = bars[-1]
    q = Query(symbol=symbol, strategy=cfg["strategy"], atr_multiplier=multiplier)
    sig = signal(q, bars, len(bars) - 1)
    ready = ist(last["time"] + 300).strftime("%H:%M") < "14:45"
    checks = {
        "momentum": lambda: 20 * clip(row["change"] / 2),
        "volume": lambda: 20 * clip(row["relativeVolume"] / 1.5),
        "liquidity": lambda: 15 * clip(row["turnover"] / 1000000),
        "technical": lambda: 25 if sig["side"] == "BUY" else 0,
        "sentiment": lambda: 20 * breadth,
        "risk": lambda: size(cfg, daily, last, last["atr"] * multiplier, ready, cash),
        "report": lambda: technical_report(row),
    }
    futures = {name: pool.submit(fn) for name, fn in checks.items()}
    terms, reason = futures.pop("risk").result()
    direction, reports = futures.pop("report").result()
    points = {name: round(job.result(), 2) for name, job in futures.items()}
    score = round(sum(points.values()), 2)
    if row["turnover"] < 100000 or last["volume"] <= 0:
        reason = "Insufficient traded value or volume"
    if reason:
        decision = "BLOCK"
    elif sig["side"] != "BUY" or score < cfg["minScore"]:
        decision = "WAIT"
        reason = "Below score threshold" if sig["side"] == "BUY" else sig["reason"]
    else:
        decision, reason = "BUY", sig["reason"]
    return dict(
        score=score,
        points=points,
        decision=decision,
        reason=reason,
        terms=terms,
        response=dict(
            direction=direction,
            reports=reports,
            signal=sig,
            breadth=breadth,
            turnover=row["turnover"],
            relativeVolume=row["relativeVolume"],
        ),
    )
