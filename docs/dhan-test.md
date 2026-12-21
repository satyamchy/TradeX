# TradeX end-to-end test with Dhan market data

[Setup](../README.md) / [Table and column reference](database.md)

**Objective.** Verify one real Dhan connection and the full browser workflow without sending any order to Dhan. The broker adapter reads market data and account books. TradeX BUY, SELL, Guardian and automation actions operate on simulations. The token itself is sensitive and may carry broader rights outside TradeX. Never paste it in this document, chat, frontend variables or a screenshot.

The stock symbols below are reproducible test inputs, not trade recommendations. A test passes on correct data and state transitions, regardless of direction or profitability.

~~~mermaid
flowchart TD
    A[Start one backend and the dashboard] --> B[Sign in as OWNER or TRADER]
    B --> C[Confirm PAPER and inspect DEMO]
    C --> D[Create a personal token in Dhan Web]
    D --> E[Settings: verify ID and token]
    E --> F{Connected and recent sync?}
    F -- No --> G[Verify credentials and market data access]
    G --> E
    F -- Yes --> H[Compare broker books with Dhan]
    H --> I[Watch RELIANCE and TCS]
    I --> J[Manual scan, then automatic and hybrid]
    J --> K{Usable completed candles?}
    K -- No --> L[Inspect timestamp, permissions and session]
    L --> I
    K -- Yes --> M[Inspect rank, rejection and analysis]
    M --> N[Signals and historical backtest]
    N --> O[DEMO paper fill and Guardian]
    O --> P[NSE paper test with real data]
    P --> Q[Compare history and unchanged broker orders]
    Q --> R[Stop automation, test roles and sign out]
~~~

## 0. Before you start

1. Use the [README](../README.md) startup commands. If the desk is running, open [localhost:5173](http://localhost:5173) or the [built dashboard](http://127.0.0.1:8000). Pick one host for the session. Cookies are host-specific. Use a private window for a second user.
2. Verify PAPER in the header. Keep TRADING_MODE=paper and LIVE_TRADING_ENABLED=false. Do not use an external order-entry screen. Use a dedicated TRADER for new paper experiments if you want to preserve existing simulations. Link a real account only to its intended permanent owner.
3. Prefer a normal NSE equity session when Dhan shows current quotes. Confirm the exchange is open independently. Holidays, delayed data and recently closed bars can affect the result. Outside market hours, complete the DEMO, access, historical and saved-data checks. Repeat freshness-dependent checks during an open session.
4. Write down the starting state without secrets. Record time in IST, role, starting paper balances, open simulated positions, broker order count, last broker trade and sync time. Check for pending Guardian actions. Stop existing simulations only when appropriate.
5. For each test record the test ID, expected outcome, actual outcome, timestamp, browser and pass/fail. Keep failed requests' HTTP status and a sanitized error. Do not export cookies, authorization headers, funds or personal account details.

## 1. Login, navigation and session tests

| ID | Steps | Expected outcome |
| --- | --- | --- |
| A1 | Open a private window at /#/trading. Try an incorrect password once, then use the configured username and correct password. | Login appears first. Bad credentials reveal no private data. Successful login opens the dashboard. There is no public signup. |
| A2 | Toggle the sidebar, open Profile and reload. Sign out and sign in with email. | Navigation collapses and expands. The role and profile match the signed-in user. Logout clears the desk. |
| A3 | In browser developer tools, inspect the Network status of auth/me, snapshot and events. Avoid copying request headers. | Authenticated HTTP calls succeed. The WebSocket opens and receives snapshots. Streaming is a desk connection, not a tick feed. After logout auth/me returns 401. |
| A4 | With a disposable user, open two sessions, change the password from Profile and try the old password once. | Both sessions cease to authorize. Only the new password works. JWT expiry is 24 hours and is covered by automated tests. |

A login 405 usually means an old backend is still on port 8000. A 403 on writes suggests checking TRUSTED_ORIGINS and the exact browser host. A refused connection means FastAPI is still starting or unavailable. A signed-out WebSocket rejection is expected. If the dashboard keeps reconnecting after a restart, reload it and sign in again.

## 2. Connect Dhan and compare the real books

**B1. Generate the token.** Sign in to [Dhan Web](https://web.dhan.co/) using the intended account. Under the profile, open the trading and data API area. Generate an access token for a recognizable application name. This integration does not require an order postback. See [Dhan's token instructions](https://dhan.co/support/platforms/dhanhq-api/how-do-i-generate-an-access-token-for-using-api/). Confirm your account has access to the market data you plan to test.

**B2. Link the correct owner.** In TradeX, select Settings. Enter the Dhan client ID and access token in the private form. Click Verify and connect. The backend checks the client ID against the fund-limit response before saving credentials. An account already linked to another user must be rejected. Do not test ownership by copying a real token into another user's session. Use the automated duplicate test instead. Renew an expired token on the same account through the same form.

**B3. Observe the refresh.** Wait for Connected and a fresh sync time. The normal connected refresh is around 15 seconds. After a failure the retry can take around 60 seconds. A valid funds response does not prove permission to retrieve every historical or quote endpoint.

| Page | Compare with Dhan | Expected outcome |
| --- | --- | --- |
| Dashboard | Funds, broker positions and latest orders | Two paper wallets are separate from broker funds. The order preview is limited. |
| Funds | Available balance, used margin and time | Compare the same fields at similar times. A missing field does not establish a zero balance. |
| Orders | Symbol, order ID, side, quantity, filled quantity and status | Real orders appear read only. An empty account can legitimately have no orders. |
| Trades | Symbol, fill price, quantity and exchange time | A completed execution differs from a pending or rejected order. |
| Positions | Product, net quantity and average price | Use the lower Dhan table for the actual account. The upper Guardian controls are simulated. |
| Holdings | Security ID, total and available quantity | Holdings may differ from intraday positions. Do not add overlapping books together. |

No actual orders or holdings are needed. Mark unavailable comparisons as skipped and exercise the corresponding UI with DEMO. Do not open a real position for a test.

## 3. Market Watch

**C1.** Add RELIANCE and TCS. Select each, then add INFY and remove it. Repeated additions should not create duplicates. The list accepts up to 12 symbols. Switch to DEMO to verify a synthetic chart. This list belongs to the current user in the current browser.

**C2.** On a real symbol choose 1, 5, 15 and 30 minutes. Toggle EMA 9/21, VWAP and Bollinger bands. Compare the last completed five-minute candle with Dhan using the same instrument, exchange and interval. Match bar start and end times. A changing last-traded price can differ from a completed candle. Observe the quotes table across at least two refreshes. It polls roughly every six seconds when active.

**C3.** Start EMA scan, wait through a refresh, inspect the side and reason, then stop the scan. The scan evaluates five-minute bars approximately once a minute. Confirm no paper or real order was placed. Try an invalid symbol separately. It should show unavailable data or a validation message rather than synthetic broker prices.

## 4. Scanner, profiles and research

1. **D1 - manual baseline.** Open Stock Scanner. Set Selection to MANUAL, Data source to Dhan, Minutes to 5 and Research horizon to INTRADAY. Search for RELIANCE, TCS and INFY. Add exact symbols when needed. Remove and re-add a chip. Disable Auto-forward. Run scanner. Inspect processed, usable, failed, selected, calls, retries and elapsed time. Manual selection bypasses screening filters, but invalid or stale data can still prevent analysis.
2. **D2 - examine evidence.** Select All, Selected and Rejected. Filter by a symbol, sector or reason, sort by score, and try pagination on a larger scan. Open a symbol. Check provider, bar time, relative volume, comparable sessions, indicator values, score breakdown and condition checks. Change chart overlays and close detail. An old migrated scan can show a chart-expired message while its metrics and report remain available.
3. **D3 - research.** On a usable selected row, tick the checkbox and press Analyse selected. Open its details and inspect direction, market, participation, structure, scope and analysis ID. Refresh results. Previously analysed rows should retain their report and not be resubmitted. A stale result requires a fresh scan. No order should appear.
4. **D4 - saved configuration.** Change price, relative volume, turnover, RSI, change percentage, score, VWAP and sector filters. Enable Momentum, Unusual volume or both. Keep weights totaling 100. Name the profile Local Dhan test and save. Reset filters and reload the profile. Verify settings and manual selections return. An invalid range or total must be rejected.
5. **D5 - automatic.** Start with Nifty 50 before larger universes. Check stage updates and rejection counts. Raise the minimum score to exercise no matches, then restore defaults. Dhan scanner history is requested per symbol. Stop if rate limits appear. A missing Nifty comparison can yield zero relative or sector points. The Dhan adapter currently skips the index benchmark.
6. **D6 - hybrid.** Select HYBRID and add a manual symbol alongside a universe. Check there is only one row per symbol. Set Auto-forward to one and the shortlist limit at least one. Verify only eligible matches are forwarded. No eligible match is a valid outcome. Switch to 15 minutes and SWING to verify the report's coverage warning.
7. **D7 - stop and recover.** During a longer scan click Stop scanner. Allow the current batch to finish. Check the history menu for the stopped run. Refresh results and reopen a completed scan. Try an alternative Yahoo scan separately. Do not expect identical candles from different providers. A Watchlist universe needs symbols in the scanner itself.

## 5. Signal and backtest controls

**E1.** In Strategies and Signals choose DEMO, 5 minutes, EMA Fast 9 and Slow 21. Evaluate signals. Check latest and historical results. Set Fast equal to Slow to check validation. Restore 9 and 21. Repeat with RELIANCE using Dhan data.

**E2.** Repeat for SMA, VWAP, Opening range, Volume, Retest, Previous day, RSI, Bollinger and Supertrend. Record timestamp, result and reason. A neutral signal is valid. These controls do not change the automatic trading strategy.

**E3.** In Backtesting choose a short historical range with completed sessions, at most 30 days. Use the same symbol, interval, capital and cost for comparisons. Click Run backtest. Verify the source, wins, number of trades, net P&L, final capital, costs, equity curve and trade table. Repeat with a different round-trip cost. A zero-trade run has no equity curve. Confirm neither wallet changed.

## 6. Paper execution and risk limits

**F1. Start safely.** Select Trading - DEMO and Stop automation. Confirm the wallet is flat. Check starting cash and limits. Save test allocation, risk per trade, daily loss and trades per day within the form's limits. Toggle trailing stop and verify that the saved choice survives a reload. Record the old values for restoration.

**F2. Rejection and fill.** With a deliberately low paper risk limit, use a test share count and distance whose product exceeds it. Check rejection and unchanged position. Restore the limit, choose one share and a valid stop distance within the budget, then BUY. Inspect entry, stop, target, trace and the position table. A long DEMO position should appear in Positions. Run Guardian checks below before closing it. DEMO advances while managing an open position, so a rule may close it first.

**F3. Exit and short.** Use Exit paper position. Resolve any loss approval in Positions. Once flat, try a manual SELL and confirm it opens a simulated short. Exit and inspect the resulting events. Do not use SELL to close a long.

**F4. Automation.** Start automation in DEMO. Observe new completed bars and EMA decisions. Pause entries, then stop automation. Both retain checks on open positions. Manual orders are available when stopped. Try Emergency stop & exit only on a test wallet. Confirm the position closes or shows a pending exit. An unresolved loss approval or missing market data can prevent an immediate exit.

**F5. NSE rehearsal.** Choose NSE with no open position and automation stopped. Enter RELIANCE and click Set NSE symbol. Verify the source and last completed five-minute bar. During an open session, test one simulated entry with a stop distance within the paper limits. The code requires recent completed data, adequate history, a valid session and a bar time before 14:45 IST. If it rejects stale data, wait for a new completed bar. Do not bypass the checks. Exit, confirm paper history and compare the Dhan order book again. Never place a real order to validate this flow.

## 7. Guardian and loss approvals

**G1.** Use a DEMO long from F2. Open Positions. Compare mark, average, quantity, simulated availability and gross P&L. Try Analyse now and Analyse all. Read source, confidence, reason, recommendation, fees, suggested exit and warning. View analysis history, then close it.

**G2.** Open Purchase reason, targets and automation. Set a reason and just one target type. Test a cutoff, trailing percentage, optional share count and interval. Use 0 to turn scheduling off or at least five minutes to test it. Reject invalid combinations such as both a target price and percentage. Save and reload. First leave auto exit off.

**G3.** Use Sell manually, cancel, then reopen it. On a multi-share DEMO position, submit a one-share paper limit at or below the current mark in valid increments. Confirm available quantity falls by one only after a valid fill. If the estimate is negative, test Reject loss exit, then request a new sale. Review fees and approve the new loss only in the simulation. An expired, reused or stale approval must not cause a second sale. An approval is normally valid for two minutes.

**G4.** On a separate DEMO position, test Enable auto exit and a target. Check the one-shot rule and recent exits. Disabling Guardian after taking control of a paper position leaves exits manual. Clear any outstanding approvals and restore the original rule settings. For real holdings, inspect the read-only book and optional analysis only. Do not assume the simulation freezes a changing broker position.

## 8. Analytics, roles and cleanup

| ID | Check | Expected outcome |
| --- | --- | --- |
| H1 | Activity and Analytics - switch DEMO and NSE. Filter by module, date or action and choose a trace. | Correct wallet history, realised P&L, win rate, drawdown, strategy totals and recent API calls. A Guardian notification does not add a second fill. |
| H2 | OWNER - User Management. Create a test TRADER and an unassigned VIEWER. Sign in using separate browser profiles. | Each trader starts with their own wallet and scan history. An unassigned viewer has no dashboard data. Neither can manage users. |
| H3 | Assign the viewer to a test trader's dashboard. Sign back in after the change. | Only cash and unrealized P&L appear. Broker books, credentials, scanner and automation are absent. Direct protected routes are denied. |
| H4 | Change the test user's role or clear Active and save. | Existing sessions lose access, including the stream. Inactive login fails. Keep a functioning OWNER account. |
| H5 | Stop scanning and paper automation. Review positions, loss approvals and simulated exits. Compare broker orders and trades with the baseline. | TradeX tests produced no new Dhan orders. Explain any independent changes using the broker's timestamps. Restore limits and deactivate temporary users. |
| H6 | Sign out, refresh, and open a protected page again. | Login is required. A different account must not see the previous dashboard, saved filters or watchlist. |

## Record the run

| Test ID | Time IST | User role | Symbol and source | Expected | Observed | Pass / fail / skipped |
| --- | --- | --- | --- | --- | --- | --- |
| B2 | | | Dhan | Connected | | |
| D3 | | | | Saved technical report | | |
| F5 | | | | NSE simulation only | | |
| H5 | | | | No Dhan order from TradeX | | |

A useful bug report includes the test ID, exact control, data source, market state, timestamp, redacted error and whether refreshing changed the outcome. Leave out access tokens, client IDs, financial details, passwords and cookies.
