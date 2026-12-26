# Module map

| Directory under backend/modules | Ownership | Example |
|---|---|---|
| M1_stock_selection | Discovery, filters and scanner batches | Screen candidates by liquidity |
| M2_tradingagents | Market history, technical evidence, research, backtesting and analysis jobs | Calculate indicators for a selected symbol |
| M3_decision_engine | Decision, sizing, risk, paper sessions and live authorization | Validate a proposed purchase and persist its intent |
| M4_execution | Dhan credentials, SDK and HTTP transport, paper fills and reconciliation | Fetch a user's holdings |
| M5_position_monitoring | Guardian evidence, advice, exit approvals and monitoring | Flag a partial exit for review |
| M6_activity | Events, timelines, usage and performance | Reconstruct a journey by correlation ID |

Controllers coordinate these services. models owns persistence and config wires optional pipeline providers and runtime. The public desk fetches data on request. Token maintenance does not authorize orders. Preserve the M2 vendor subtree. See [Dhan integration](DHAN_API.md).

## Debugging entry points

Paths are relative to the module directory in the table above.

| Module | File | Function | Scope |
|---|---|---|---|
| M1 | discovery.py | discover_stocks | Validate a manual or saved profile and start the user's scanner |
| M2 | analysis/analysis.py | analyze_stock | Construct a single TradingAgents request and use the configured service |
| M3 | decision.py | evaluate_trade | Load a completed analysis for its owner and reuse or evaluate the decision |
| M4 | orders.py | execute_order | Check the persisted approval and matching intent before execution service revalidation |
| M5 | guardian/guardian.py | evaluate_position | Combine model or technical advice with estimated fees. Advice cannot authorize an exit |
| M6 | activity.py | log_activity | Queue filtered events under the current owner and correlation ID |

The analysis and guardian packages export the named functions directly. M3 and M4 handoff classes supply the injected services used by the pipeline. The desk keeps its own gated command path. Keep specialized M4 reads and M6 transactional desk records in their existing services.

M1 ranks market and event evidence and estimates paper affordability. M2 validates saved evidence. M3 alone owns risk and authorization.
