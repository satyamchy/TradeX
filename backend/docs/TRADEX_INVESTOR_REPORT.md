# TradeX | Investor briefing
**Status as of 12 December 2026: supervised paper-trading prototype.**

TradeX connects stock research to an explicit risk decision, a paper order and a traceable outcome. An investor can follow why a stock was considered, whether the system authorized exposure, which quantity actually filled and how the resulting position performed. This review establishes software capabilities; investment returns and production readiness have not been demonstrated.

## The product in one trade

Consider a trader entering RELIANCE. The system gives the selected instrument an identity and queues research. TradingAgents evaluates available market information and produces a directional recommendation. A deterministic risk engine independently checks freshness, available funds, existing exposure and position size. A hold or rejection ends the entry path and retains its reasons.

For an approved entry, the execution service records an order reservation before submitting to its paper gateway. It tracks actual fills and reconciles uncertain outcomes. On reassessment, the monitoring service evaluates a confirmed position against its stop, target and session rule. An exit requires another risk decision and a confirmed sell. Module 6 observes this lifecycle and computes outcomes from recorded fills. This RELIANCE example illustrates the design; it is not a reported trade or return.

## Evidence and limitations

| Status | Investor interpretation |
|---|---|
| Implemented | Six separately owned backend modules; manual NSE selection, durable research jobs, deterministic decisions, paper execution and reconciliation, rule-based monitoring and authenticated observability APIs. |
| Verified offline | Compiled changed modules, registered seven M6 API paths, persisted a disposable selection, verified owner isolation, resolved six lifecycle identifiers, and exercised model-usage accounting without contacting an LLM. |
| Calculation check | Illustrative partial and complete exit snapshots yielded realized P&L of -8 currency units, two closed positions, 50% win rate, 0.5 profit factor and 50 units of realized drawdown. These are validation inputs, not portfolio results. |
| Partially verified | Existing module tests exercise provider adapters and execution logic with fixtures. Independent current-provider availability, actual paid model latency/cost and a real-data closed paper lifecycle were not established in this review. |
| Known defects or conflicts | The historical migration directory is absent. Under fresh bootstrap, four M3 assertions fail around repeated evaluation with changed inputs or sizing. Two architectural dependency assertions also fail. |
| Planned | A single-pass intraday research report, robust unattended monitoring and restart recovery, and out-of-sample strategy validation. Current intraday research still uses analyst tools and debates. |

## Verification record

The project virtual environment lacks pytest. The installed host pytest was run with project dependencies and live trading disabled. The existing M1-M5 selection returned **20 passed, 2 failed, 40 errors**. Database fixture setup encountered the absent Alembic directory. A second diagnostic run substituted the current fresh-database initializer in memory for the fixture migration call. It returned **56 passed, 6 failed**. This second result verifies a different initialization path and does not validate upgrades. Neither result establishes a complete green end-to-end run. No live order was submitted.

## Investment diligence

The highest-consequence boundary is a broker accepting an order while the application loses the acknowledgement. Duplicate protection exists, but operational readiness requires repeatable evidence that a restart reconciles that original order. The next risk is an open position during a feed outage or missed reassessment. A recorded stop level alone cannot protect a position without a fresh observation and confirmed exit.

The principal research bottlenecks are sequential agent debates, provider latency and repeated tool calls. Accurate cost comparison requires measuring the same stocks and dates with equivalent data. Activity retention is bounded, and realized drawdown omits open-position losses. Historical model and indicator associations do not establish causation.

**Recommended next milestone:** demonstrate a replayable paper lifecycle with a partial fill, an interrupted acknowledgement, restart, successful reconciliation and confirmed exit. Acceptance requires one economic entry, one bounded exit, matching account and order records, an owner-scoped timeline and independently reconciled P&L. Record provider versions, timestamps and costs before presenting performance claims.

## Presentation outline

1. **What the investor can inspect** - follow one stock from selection through its decision and confirmed outcome.
2. **Where risk is controlled** - show a rejected entry alongside the approved-intent path and explain why uncertain orders require reconciliation.
3. **What has been demonstrated** - show the offline verification record, M6 timeline and illustrative calculation with their scope.
4. **What funding would de-risk next** - reproducible setup, crash recovery, reliable exit monitoring and measured research economics.

## Technical appendix

- [Architecture and module diagrams](TRADEX_ARCHITECTURE.md)
- [Failure scenarios, risk ratings and duplicate-order analysis](TRADEX_FAILURE_ANALYSIS.md)
- [Top ten improvements, staged delivery and operational difficulty](TRADEX_IMPROVEMENTS.md)
- [Paper-only manual verification guide](TRADEX_TESTING_GUIDE.md)
- [Cleanup candidates and deletion risks](CODEBASE_CLEANUP.md)
