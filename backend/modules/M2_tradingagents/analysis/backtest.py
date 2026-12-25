"""Historical long-only replay with next-open fills and hypothetical approvals."""

from decimal import Decimal as D
from utils.nse_session import ist
from modules.M5_position_monitoring.approvals import sale_terms
from modules.M3_decision_engine.session import evaluation as analysis_service
from modules.M1_stock_selection import factors as discovery_service
from modules.M3_decision_engine.session.execution import position
from modules.M5_position_monitoring.session_monitor import monitor
from modules.M3_decision_engine.session.sizing import fill, size
from modules.M3_decision_engine.session.trading import empty_day


def run(desk, setup):
    cfg = setup.model_dump(mode="json")
    data = discovery_service.load(desk, cfg)
    by_time = {s: {b["time"]: i for i, b in enumerate(bars) if i >= 300} for s, bars in data.items()}
    times = sorted(set.intersection(*(set(index) for index in by_time.values())))
    if len(times) < 2:
        raise ValueError("Insufficient common watchlist history")
    initial = equity = peak = D(cfg["capital"])
    drawdown = total_fees = D(0)
    trades, daily, pos = [], empty_day(), None
    multiplier = desk.paper.atr(cfg["strategy"])
    for i, stamp in enumerate(times):
        day = str(ist(stamp).date())
        if daily["day"] != day:
            daily = empty_day(day)
        last = i + 1 == len(times) or times[i + 1] != stamp + 300
        window = {s: bars[: by_time[s][stamp] + 1] for s, bars in data.items()}
        if pos:
            symbol = pos["symbol"]
            bar = window[symbol][-1]
            exit_order = monitor(pos, bar, cfg, daily, "End of continuous data" if last else None)
            if exit_order:
                mark = bar["close"] if last else data[symbol][by_time[symbol][stamp] + 1]["open"]
                out = fill(mark, cfg)
                terms = sale_terms(pos["entry"], pos["quantity"], out)
                net = D(terms["net"])
                total_fees += D(terms["fees"])
                daily["net"] = str(D(daily["net"]) + net)
                equity += net
                peak = max(peak, equity)
                drawdown = max(drawdown, peak - equity)
                trades.append(
                    dict(
                        symbol=symbol,
                        quantity=pos["quantity"],
                        entry=pos["entry"],
                        exit=str(out),
                        reason=exit_order["reason"],
                        time=stamp + 300,
                        pnl=str(net),
                        net=str(equity - initial),
                        fees=terms["fees"],
                    )
                )
                pos = None
            continue
        if last:
            continue
        candidates = []
        for symbol, bars in window.items():
            try:
                result = analysis_service.evaluate(
                    symbol, bars, cfg, daily, discovery_service.breadth(window), equity, multiplier
                )
            except (ValueError, KeyError):
                continue
            if result["decision"] == "BUY":
                candidates.append((result["score"], symbol))
        if candidates:
            _, symbol = max(candidates, key=lambda r: r[0])
            opening = data[symbol][by_time[symbol][stamp] + 1]["open"]
            previous = window[symbol][-1]
            terms, blocked = size(
                cfg, daily, dict(close=opening), previous["atr"] * multiplier, True, equity
            )
            if not blocked:
                pos = position(
                    dict(terms, journey_id="historical", symbol=symbol, fill=terms["limit"]), day
                )
                daily["count"] += 1
    return dict(
        trades=trades,
        net=str(equity - initial),
        fees=str(total_fees),
        maxDrawdown=str(drawdown),
        wins=sum(D(r["pnl"]) > 0 for r in trades),
        start=times[0],
        end=times[-1],
    )
