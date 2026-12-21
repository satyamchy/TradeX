# 5. Paper trading

[Testing guide](../dhan-test.md) / [Data dictionary](../database.md)

**Trading** opens DEMO or NSE. Both are simulated. DEMO replays synthetic bars. NSE uses Dhan candles and needs a working feed. Each wallet has one active symbol and at most one open position. Switch wallets to compare independent state. Stop automation and close the paper position before using Set NSE symbol.

Save limits sets the allocation, risk per trade, daily loss cap, trades per day and optional trailing stop on completed closes. Manual BUY opens a simulated long. SELL opens a simulated short when flat. Use Exit paper position to close an existing position. Shares and stop distance drive the displayed risk estimate. Read the last command and position fields after every action. The server can reject insufficient capital, missing data, invalid prices and risk violations.

| Button | Result |
| --- | --- |
| Start automation | Allow the existing five-minute EMA 9/21 simulation to evaluate entries. |
| Pause entries | Block new entries while retaining exit checks. |
| Stop automation | Stop automatic entries and allow manual ones. Open positions remain monitored. |
| Emergency stop & exit | Request exit. Verify the wallet is flat. Missing data may leave the exit pending. |

Wallet state, duplicate-command protection and fill history commit together. Each command has a unique request key. A repeated delivery cannot apply the same command twice. Signing out does not turn off background monitoring. Stop automation explicitly.

Trace frontend/src/Paper.tsx through backend/app/desk/router.py step, paper.py, ledger.py, risk.py and analytics.py. Look at paper_wallets, operation_requests and trading_events. Real Dhan orders are outside this path.
