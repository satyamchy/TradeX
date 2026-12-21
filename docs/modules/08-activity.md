# 8. Activity and analytics

[Testing guide](../dhan-test.md) / [Data dictionary](../database.md)

Select **Activity and Analytics**, then select DEMO or NSE. Realised P&L uses paper exit records for that wallet. Win rate counts profitable exits. Drawdown tracks the largest fall from an earlier cumulative realised peak. Strategy rows show trade counts, P&L, expectancy and profit factor. These metrics do not include open P&L or brokerage account performance.

Recent events displays up to 200 wallet entries. Filter by module, date or action. Select a trace to follow a single position and return to All traces to clear it. API calls displays up to 100 recent desk activity records for the account. Search filters the displayed subset. The log records selected request outcomes, scan actions and sanitized Guardian actions. It is not a full authentication audit.

Financial history comes from trading_events with source paper. Guardian notifications about the same sale have source guardian and never add a second P&L. activity_logs stores the searchable summaries. ACTIVITY_RETENTION_DAYS defaults to 90. Cleanup runs on a subsequent log write at most once per active desk per day. Set 0 to disable automatic cleanup. It does not delete trading events.

Trace frontend/src/Paper.tsx History, hooks/useAudit.ts, backend/app/desk/analytics.py, paper.py and ledger.py. If totals appear stale, check the streaming indicator, selected wallet, trace filter and whether the position has actually closed.
