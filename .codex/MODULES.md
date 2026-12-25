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
