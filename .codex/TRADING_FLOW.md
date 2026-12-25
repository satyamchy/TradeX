# Trading flow and controls

1. Discovery/scanning creates user-owned batches and candidates.
2. Analysis runs through M2/M3 providers and records an analysis result.
3. A journey records the stock stage, decision, score, rationale and eventual order IDs.
4. Paper execution uses the paper broker and ledger by default.
5. Live execution is blocked unless trading controls, environment readiness, same-day explicit authorization and broker authentication all pass.
6. M5 positions and M6 activity record fills, events and P&L; the M5 guardian monitors risk when the user explicitly requests monitoring.

Market data and monitoring have no automatic refresh timers, startup fetches or background polling. Users explicitly fetch/refresh/search or activate streaming. Cached results are reused and duplicate requests are coalesced. Token renewal is the only scheduled exception and never retries orders; renewal failure disables live trading and surfaces status/error information.
