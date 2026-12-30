# Trading flow and controls

## Recurring paper sessions

If the NSE feed and its cache have no dates for 2027, the scheduled paper worker uses weekday closures from [NSE capital-market circular 78111](https://nsearchives.nseindia.com/content/circulars/CMTR78111.pdf). This fallback is restricted to 2027 regular paper sessions and leaves live readiness untouched. Recheck exchange amendments before relying on the offline calendar. Other years without coverage still block entries.

State transitions, market input checks, per-symbol rankings and reasons, control actions, approvals, paper fills, position monitoring and summaries write evidence in the same ledger transactions. Repeated identical status heartbeats do not create duplicate log entries. The on-demand JSON export contains strategy, symbols and simulated amounts. Review before sharing. The local technical engine does not invoke a hosted LLM.

Enable from the dashboard after reconciling any other session. The worker checks the account, profile controls and Dhan readiness before data reads and again before advancing. It checks readiness even outside market hours, checks the NSE calendar from 09:00 IST, loads watchlist history from 09:15 and evaluates completed five-minute candles from 09:20. Missing current-year holiday data blocks entries. Only regular sessions are supported. No catch-up orders, synthetic fallback, hosted language model calls or live dispatch.

The 14:45 entry cutoff and 15:15 square-off checks apply. Existing wallet and session approvals remain in force, including loss approvals. Stop or pause blocks entries while an open position continues to receive candle checks. Emergency requests an exit subject to fresh prices and approvals. At 15:45 the active worker records a summary for the current session including unresolved exposure. Keep the server awake. A suspended worker cannot monitor positions or issue timely reports.

1. Discovery/scanning creates user-owned batches and candidates.
2. Analysis runs through M2/M3 providers and records an analysis result.
3. A journey records the stock stage, decision, score, rationale and eventual order IDs.
4. Paper execution uses the paper broker and ledger by default.
5. Live execution is blocked unless trading controls, environment readiness, same-day explicit authorization and broker authentication all pass.
6. M5 positions and M6 activity record fills, events and P&L; the M5 guardian monitors risk when the user explicitly requests monitoring.

By default market data and monitoring have no automatic refresh timers, startup fetches or background polling. Users explicitly fetch/refresh/search or activate streaming. Cached results are reused and duplicate requests are coalesced. Token renewal and explicitly scheduled discovery are exceptions. Renewal never retries orders; renewal failure disables live trading and surfaces status/error information.

Guardian advice retains recommendation and adds action. The technical fallback can flag a mark below the prior 200 completed sessions' average when RSI is below 40. Scheduled analysis remains callable without starting a timer. Legacy M5 paper handoff rejects missing prices, quantity mismatches and losses after estimated fees at the lower of the mark and proposed fill. Only the desk has an explicit expiring loss approval flow. Guardian events share the paper transaction. Optional request summaries cannot turn a committed fill into a failed HTTP response.

Trace a desk command from routes/m3_command_routes.py through controllers/m3_command_controller.py into M3_decision_engine/session. M3 validates risk and commits the sent intent before calling M4. Reconcile uncertain outcomes by correlation ID. Never replay an order because activity recording failed. Workers use the same services directly. Keep loss approval explicit and user-scoped. See [Dhan integration](DHAN_API.md).

Saved scanner profiles with scheduleAt explicitly opt into weekday NSE session scans in IST. Direct requests without a validated signal use local M2 validation. Discovery never places orders.

M1 forwards a server-built M2AnalysisRequest. TECHNICAL is independent of AI settings. AI_ASSISTED and DEEP_RESEARCH use optional symbol-keyed reviews in groups of five. Reject stale, incomplete or unsuitable setups. WATCH and CONSIDER_LONG are advisory. M3 retains all sizing, funds checks and authorization. No scan or research request starts trading.

A running NSE paper Command Center session consults the latest completed same-day intraday assessment for each configured symbol. REJECT, WATCH and incompatible or expired assessment evidence block a linked entry. CONSIDER_LONG must still pass the existing strategy, sizing, safety controls and approval policy. Recheck the assessment before simulated submission. Independent strategy sessions without a matching assessment retain their previous behavior. DEMO and live paths remain separate. Discovery never starts a session.
