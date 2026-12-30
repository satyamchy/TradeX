# Module map

M3 session/autopilot.py coordinates scheduled paper sessions. M1 loads watchlist histories, M2 supplies local technical evidence, M3 checks policy, M4 simulates fills, M5 evaluates completed candles and the M6 event ledger receives the daily summary. The job calls services directly under config/scheduler.py.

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

Desk research entry points are M2_tradingagents/analysis/assessment.py analyze_batch and analyze_manual. M1 scanner/analysis.py builds a typed brief. StockAnalysisResult is the advisory M3 input. See [Dhan integration](DHAN_API.md).

## Desk research handoff

The authenticated desk shares one scanner store per user. The scanner reads saved symbols, constructs M2AnalysisRequest values and calls analyze_batch directly. A saved profile with scheduleAt and forward greater than zero runs the same path. The manual endpoint calls analyze_manual without a discovery run. Both functions live in modules/M2_tradingagents/analysis/assessment.py. The separate preview analyze_stock interface still uses TradingAgents.

- TECHNICAL checks complete, current studies and ignores AI settings. STRATEGY_ONLY and unvalidated DIRECT_STRATEGY profiles resolve to TECHNICAL.
- AI_ASSISTED requests per-symbol JSON findings from the configured research provider. The service maps by symbol, ignores duplicates and unknown symbols, and retains only supplied source URLs. Missing findings limit an otherwise positive setup to WATCH.
- DEEP_RESEARCH also checks missing company context and seeks further company news. Headline matches indicate possible exposure. Multiple publishers may repeat the same announcement. Industry consistency does not establish revenue exposure.

StockAnalysisResult records REJECT, WATCH or CONSIDER_LONG. Suggested levels use the observed close, one ATR below and two ATR above for a qualifying long setup. Confidence is null without a calibrated estimate. Saved results preserve the original research correlation. When another scan reuses the assessment, M6 links that scan to the existing analysis ID.

M3_decision_engine/decision.py load_assessment reads a completed result for the supplied authenticated paper ledger. Check expiry again before considering account risk. Loading an assessment creates no order or trade intent.

M3 session/trading.py and session/execution.py call decision.paper_research for applicable NSE paper entries. M4 command_fill confirms the simulated limit. M5 receives the original rationale and invalidation conditions in the position. Command journey and assessment events link via the assessment correlation ID in the activity ledger.
