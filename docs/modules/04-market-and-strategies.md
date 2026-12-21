# 4. Market Watch, strategies and backtesting

[Testing guide](../dhan-test.md) / [Data dictionary](../database.md)

**Market Watch** accepts up to 12 symbols. Add a symbol, choose it in the dropdown and remove it with Remove. The list is stored in that user's browser profile and will not synchronize to a different device. DEMO uses synthetic candles. NSE uses the user's Dhan adapter. Switch between 1, 5, 15 and 30 minute candles. Try EMA, VWAP and Bollinger overlays and inspect the last completed bar. Dhan quote polling is separate from candle completion. Start EMA scan evaluates the watchlist on five-minute bars every minute. Stop it when finished.

**Strategies and Signals** evaluates one symbol and interval. Choose an entry rule, adjust Fast and Slow for EMA and click Evaluate signals. Inspect latest and historical signals. The choices are EMA crossover, SMA crossover, VWAP retest, opening range, volume breakout, breakout retest, previous-day range, RSI, Bollinger reversion and Supertrend. These choices do not reconfigure paper automation.

**Backtesting** adds From, Through, Capital and flat round-trip cost. Use up to 30 days of history. Run backtest to see net P&L, final capital, costs, wins, trades and the equity chart when trades exist. The simulation uses one share per trade and no overnight carry. Compare identical dates and costs across rules. A no-trade result can be valid.

Trace frontend/src/Market.tsx, Study.tsx and Chart.tsx through backend/app/desk/router.py, market.py, rules.py and strategy.py. The endpoints are /market, /quotes, /scan, /strategies, /signals and /backtest under /api/v1. A watchlist EMA scan differs from the saved, ranked Stock Scanner. Research requests can generate activity entries but do not change paper balances.
