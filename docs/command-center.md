# TradeX Command Center

## Audit and implementation plan

The running app is app.desk.main (single worker, SQLAlchemy). Its users table already owns identity and roles. Sessions are revocable login tokens. Broker secrets are encrypted, controls live on users, and desk_preferences mixes model configuration with notifications. Scanner runs and results feed M1 candidates and M2 reports. journey_links correlates traces but cannot represent stage outcomes. Wallets mix state and positions. The legacy pipeline is a separate runtime and is outside this migration.

1. Consolidate settings and providers in a forward-only, repeatable migration. Retain legacy sources for rollback. Preserve the scanner result ID as the discovery identity during backfill.
2. Journal each discovery atomically. Keep reconciliation records separate. Reuse the scanner, strategy rules, Guardian checks and ledger transaction lock.
3. Exercise the same deterministic decisions, sizing and friction in historical replay and paper sessions. Require explicit live authorization and verify broker state before routing.
4. Expose session controls, results, historical search and metrics via the authenticated desk. Verify isolation, rollback, loss approvals, idempotency and restart behavior with temporary databases.

Back up the database and CREDENTIALS_KEY separately before rollout. Test a restored copy with python -m config.init_db from backend first. Do not run mixed backend versions. Undo a cutover by restoring the backup with the previous code and key, reconciling any broker activity since the backup first.

## First paper session

1. Start the existing single-worker app. Open Dashboard and leave PAPER, Manual and DEMO selected. Enter capital, maximum exposure, risk per trade, daily loss and entry caps. Run backtest for a historical comparison.
2. Start the paper session. Each replay step advances one completed five-minute candle. Review the score, proposed quantity, stop, target and estimated loss. Open the associated journey for the factor evidence and technical report.
3. Approve or reject a purchase. Manual mode also asks before any exit. Automatic purchases require both the session and corresponding wallet approval switches to allow them. Change wallet policy in Trading / Automation while the wallet is flat and stopped. Every projected net loss still needs a separate approval tied to its quantity and limit.
4. Pause blocks new entries and allows Resume. Stop ends entry automation. Both leave position monitoring active. Emergency Stop blocks entries and requests an exit. Profile restrictions, approvals, fresh market data and broker availability still apply. In-flight orders can fill. These controls apply to the command session, independently of the two original wallets and scheduled research.
5. Review equity, drawdown, expectancy, win rate and trade count in Session evaluation. Search all sessions under Activity / Stock journeys. Trading / Session orders links recent tickets to evidence. Earlier research and order traces remain available in the original timeline.

## Calculation conventions

- Command sessions are long-only with one open position and up to 12 watchlist symbols. Choose DEMO alone or use Dhan candles for NSE symbols. Data must have a common completed bar and sufficient comparable volume history. An unavailable provider can stall the watchlist. After entry only the held symbol is needed.
- Momentum earns up to 20 points at a 2% daily rise, relative volume up to 20 at 1.5 times the same-time baseline, liquidity up to 15 at INR 1 million turnover, a bullish strategy signal 25, and watchlist breadth up to 20. Breadth is a price-based sentiment proxy. With one symbol it is binary. No news feed or language model is called by the loop. Scores measure rule fit, never probability of profit.
- A BUY needs the selected strategy signal, minimum score and passing gates. WAIT indicates insufficient signal or score. BLOCK includes low liquidity, risk limits, missing inputs and lower-ranked competing buys. Entry sizing uses a tick-rounded ATR stop and a two-distance target. The loss budget includes estimated exit slippage and charges. Daily counters persist across non-demo command sessions by user, date and execution mode. DEMO starts a fresh simulation. Separate wallets have their own P&L.
- The funnel divides purchases and risk blocks by discoveries. Completion divides closed trades by purchases. Win rate divides profitable closes by closes. A rejected approval is separate from a risk-stage rejection. Drawdown uses closed equity. Feedback is recorded for review and never silently retunes risk settings.
- Paper orders fill at the observed close with adverse slippage rounded to a ₹0.05 tick. Historical simulation uses recent data, a 300-bar warm-up and next-bar opening fills with adverse slippage. It assumes approvals, closes at the last continuous bar and reports costs separately. Both use Guardian estimates (GUARDIAN_BROKERAGE_BPS, GUARDIAN_TAX_BPS, GUARDIAN_CHARGES_BPS and GUARDIAN_FIXED_INR). These are configurable estimates, including for realized live P&L. Reconcile actual charges with contract notes. Simulation omits order-book depth and market impact.

## Live operating boundary

Live routing is off in both environment templates. It requires the production environment, live trading mode, LIVE_TRADING_ENABLED and a separate DHAN_LIVE_READY deployment attestation. Leave that attestation false unless the deployment, broker permissions, static IP requirements, instrument and order support, transaction costs and recovery procedures have been independently checked. Read access alone cannot establish write permission. Consult [DhanHQ order documentation](https://docs.dhanhq.co/api/v2/orders/place-order).

An authenticated trader must select LIVE and type AUTHORIZE DHAN LIVE for their own session. The grant is dated in IST and persists for that trading date, including across reconnects and process restarts. Logging out does not stop a session. Stop it explicitly. The service checks the account identity, books, mapped instruments, funds, exposure, market window, unresolved orders and user controls. Each submission uses a committed correlation ID. The command path submits only intraday IOC limit orders. It does not place broker-side stops.

Monitoring evaluates completed bars. Gaps, stale data, missed bars, approvals and outages can cause losses above the configured budget. An unknown submission stays blocked for correlation lookup. A terminal partial sale leaves the remaining quantity under monitoring. Verify unresolved orders and actual exposure directly on Dhan. A missing broker record, manual broker adjustment or exposure carried past authorization expiry can require operator reconciliation. Never clear an order claim to force a retry.

## Code map

The API enters through routes/command_routes.py and controller/command_controller.py. Session orchestration, filtering, risk, execution, Guardian evaluation, backtesting, reconciliation and persistence are under app/command. The existing ledger supplies user scoping, idempotency and transaction serialization. Dashboard updates reuse the authenticated snapshot socket. Viewers receive only their original shared balances.

The migration copies encrypted credentials, controls, profiles and provider configuration. It backfills scanner discoveries and available technical reports. It does not guess links for previously uncorrelated fills. Keep the original database and encryption key until you have compared user counts, settings, scanner history and all open exposure. Run the repository regression runner on temporary databases before deployment.
