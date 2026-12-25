# 7. Position Guardian

[Testing guide](../dhan-test.md) / [Data dictionary](../database.md)

Open **Positions** or **Holdings**. For a supported long position, inspect quantity, available quantity, entry, current mark, pending orders and freshness. Guardian can block simulated sales when data is stale, an order is pending or availability cannot be established. Broker holdings remain read only.

1. Choose **Analyse now** for one position or **Analyse all** for the displayed workflow. Review source, confidence, reasoning, risk, suggested sell, cutoff, fees and timestamps. A recommendation alone never submits a sale.
2. Expand **Purchase reason, targets and automation**. Enter a reason. Choose either target price or profit percentage. Set cutoff, trailing percentage and optional shares. An interval of 0 disables scheduling. The service accepts intervals of 5 to 1440 minutes when invoked by a job. Saving an interval does not start background monitoring. Save settings.
3. Leave **Enable auto exit** off during initial testing. When enabled it is one-shot. For a managed paper position it replaces the normal replay exit policy. Turning it off leaves exits manual.
4. **Sell manually** opens the paper LIMIT form. Enter a positive number of available shares and a minimum price at or below the mark. Cancel closes the form. Submit paper limit simulates a fill, subject to validation. Use a target for a price above the mark.
5. For a loss, inspect the fees, amount, quantity and expiry. **Reject loss exit** clears the request. **Approve loss exit** must reference the current unexpired request. Changed quantities and expired requests require a new review.
6. Inspect View analysis history and recent exits. Verify the read-only broker quantity is unchanged by a simulation.

When prior daily data is available, technical advice can use a 200-session moving average alongside intraday RSI. A price below that average with RSI below 40 can produce a SELL advisory. This rule cannot execute an exit.

Follow backend/routes/route_trading.py through controllers/trading_controller.py into modules/M5_position_monitoring/guardian. The service enforces state transitions. evidence.py collects market and position data. M6 records Guardian events in the same transaction as the paper fill. The tables are guardian_settings, operation_requests, trading_events and activity_logs.
