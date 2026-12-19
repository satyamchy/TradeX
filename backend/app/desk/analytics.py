"""Realised performance based on paper exits, in ledger order."""
from decimal import Decimal as D


def performance(rows):
    peak = equity = drawdown = D(0)
    groups = {}
    wins = count = 0
    for row in rows:
        value = D(row["pnl"])
        equity += value
        peak = max(peak,equity)
        drawdown = max(drawdown, peak-equity)
        count += 1
        wins += value > 0
        groups.setdefault(row["strategy"],[]).append(value)
    strategies = []
    for strategy, values in groups.items():
        gain = sum(v for v in values if v>0)
        loss = -sum(v for v in values if v<0)
        strategies.append(dict(strategy=strategy,trades=len(values),pnl=str(sum(values)),
                               expectancy=str(round(sum(values)/len(values),2)),
                               profitFactor=str(round(gain/loss,2)) if loss else "—"))
    return dict(pnl=str(equity),drawdown=str(drawdown),strategies=strategies,
                winRate=f"{wins/count:.1%}" if count else None)
