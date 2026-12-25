# TradeX M4, M5 and M6 audit

The public desk and the modular API have separate application roots. Both retain their existing authentication, route paths and response formats. The audit followed broker reads and writes, paper and command execution, Guardian analysis, approvals, monitoring and activity reports. A static scan covered 41 Python files in the three modules and checked their top-level dependencies against the rest of the backend. It found no top-level import cycle involving those modules. Dynamic imports and runtime behavior require separate tests.

| Module | File/function | Current behaviour before changes | Expected behaviour | Deviation | Recommended fix and outcome |
|---|---|---|---|---|---|
| M4 | app/desk/broker.py, app/dhan/auth.py and service.py | SDK and HTTP transport lived under app | M4 owns Dhan access | Multiple transport locations | Moved implementations and registry to M4 gateways. Kept previous Python imports compatible. |
| M4 | live_service.dispatch | Submitted IOC directly after committing the sent flag | Command service checks policy and M4 submits | SDK call in command service | Moved the single call to submit_ioc. Recovery still looks up the correlation ID. |
| M4 | dhan_gateway._sdk_call | Accepted dynamic SDK names and retained an unused cached client | Only known operations can run | An unknown mutation could miss the write gate | Removed the unused client and restricted SDK dispatch to explicit read and write sets. |
| M4 | M2 DhanHistoricalClient.daily | Built authenticated requests and posted candles | M2 consumes data through M4 | Transport in research | M4 daily_candles owns credentials and requests. M2 retains parsing and retry semantics. |
| M5 | Guardian routes and desk refresh | Routes and application startup file coordinated desk operations | Route delegates to controller | Scope checks and orchestration scattered | Trading controller handles scope, refresh and service calls. |
| M5 | PositionExitWorkflow | Accepted approved legacy paper exits without an independent net loss check | Loss requires explicit approval | No grant in this workflow | Block missing prices, mismatched size and estimated net losses. Existing desk approval remains separate. |
| M5 | tools.evidence and agent | Intraday indicators only and multiple legacy advice labels | Consistent actions with optional long-term context | No daily average | Added an advisory action and an optional 200-session average. RSI below 40 plus price below that average is a technical fallback rule. |
| M6 | workspace.research | Ran strategies and backtests | Record results only | Strategy dependency | Trading controller calls the existing strategy functions and sends results to record_research. |
| M6 | router.py | Queried activity and domain databases in HTTP handlers | Owner-scoped service queries | Mixed HTTP and persistence | Seven route registrations delegate to activity_controller and reports.py. |
| M6 | desk.main.audit and tracking.observed | Optional logging could mask an operation outcome | Preserve committed response or original error | Retry risk | Isolated summary and observer failures. Transactional Guardian records remain atomic with paper fills. |

## Limits and decisions

- The official SDK remains the primary broker adapter. The existing HTTP integrations for authentication, instrument download, historical data and registry reads remain inside M4. [Dhan integration reference](../.codex/DHAN_API.md)
- Order modification remains unavailable. The existing application has no approved modification workflow or persisted amendment intent. Generic dispatch rejects unsupported writes. No live route or broker permission was added.
- The Guardian uses user-scoped paper records, saved reasons and confirmed broker books. A missing purchase thesis remains unknown. Broker holdings are paper mirrors. Scheduled analysis is callable, with no new polling timer.
- The paper desk stores activity summaries in its existing ledger. Modular reporting uses its existing activity store and domain records. They have separate APIs and retention behavior. No database schema or data migration was needed.
- SDK access was checked with mocks and static inspection. No broker acceptance, live-market behavior or real orders were tested.

## Verification

| Check | Result |
|---|---|
| Backend regression runner | 358 passed in 231 seconds, including 10 new boundary cases |
| Frontend regression runner | 15 passed with zero failures or errors |
| Frontend production build | Passed with a bundle size warning |
| Ruff F checks for audited modules, routes, controllers and boundary tests | Passed |
| Git diff whitespace check | Passed |

The backend runner used temporary databases and its offline regression plugin. Browser end-to-end tests were outside these two runs.

## Modified files

- [.codex/API.md](../.codex/API.md)
- [.codex/ARCHITECTURE.md](../.codex/ARCHITECTURE.md)
- [.codex/DHAN_API.md](../.codex/DHAN_API.md)
- [.codex/MODULES.md](../.codex/MODULES.md)
- [.codex/TRADING_FLOW.md](../.codex/TRADING_FLOW.md)
- [backend/app/api/v1/router.py](../backend/app/api/v1/router.py)
- [backend/app/command/live_service.py](../backend/app/command/live_service.py)
- [backend/app/desk/broker.py](../backend/app/desk/broker.py)
- [backend/app/desk/main.py](../backend/app/desk/main.py)
- [backend/app/desk/router.py](../backend/app/desk/router.py)
- [backend/app/dhan/auth.py](../backend/app/dhan/auth.py)
- backend/app/dhan/operations.json moved to M4 gateways.
- [backend/app/dhan/service.py](../backend/app/dhan/service.py)
- [backend/controller/activity_controller.py](../backend/controller/activity_controller.py)
- [backend/controller/trading_controller.py](../backend/controller/trading_controller.py)
- [backend/modules/M2_tradingagents/dhan_data.py](../backend/modules/M2_tradingagents/dhan_data.py)
- [backend/modules/M4_execution/gateways/desk_broker.py](../backend/modules/M4_execution/gateways/desk_broker.py)
- [backend/modules/M4_execution/gateways/dhan_auth.py](../backend/modules/M4_execution/gateways/dhan_auth.py)
- [backend/modules/M4_execution/gateways/dhan_gateway.py](../backend/modules/M4_execution/gateways/dhan_gateway.py)
- [backend/modules/M4_execution/gateways/dhan_service.py](../backend/modules/M4_execution/gateways/dhan_service.py)
- [backend/modules/M4_execution/gateways/operations.json](../backend/modules/M4_execution/gateways/operations.json)
- [backend/modules/M5_position_monitoring/agents/position_guardian/agent.py](../backend/modules/M5_position_monitoring/agents/position_guardian/agent.py)
- [backend/modules/M5_position_monitoring/agents/position_guardian/routes.py](../backend/modules/M5_position_monitoring/agents/position_guardian/routes.py)
- [backend/modules/M5_position_monitoring/agents/position_guardian/service.py](../backend/modules/M5_position_monitoring/agents/position_guardian/service.py)
- [backend/modules/M5_position_monitoring/agents/position_guardian/store.py](../backend/modules/M5_position_monitoring/agents/position_guardian/store.py)
- [backend/modules/M5_position_monitoring/agents/position_guardian/tools.py](../backend/modules/M5_position_monitoring/agents/position_guardian/tools.py)
- [backend/modules/M5_position_monitoring/exits.py](../backend/modules/M5_position_monitoring/exits.py)
- [backend/modules/M6_activity/reports.py](../backend/modules/M6_activity/reports.py)
- [backend/modules/M6_activity/router.py](../backend/modules/M6_activity/router.py)
- [backend/modules/M6_activity/tracking.py](../backend/modules/M6_activity/tracking.py)
- [backend/modules/M6_activity/workspace.py](../backend/modules/M6_activity/workspace.py)
- [backend/routes/route_activity.py](../backend/routes/route_activity.py)
- [backend/routes/route_paper.py](../backend/routes/route_paper.py)
- [backend/routes/trading_routes.py](../backend/routes/trading_routes.py)
- [backend/routes/workspace_routes.py](../backend/routes/workspace_routes.py)
- [docs/modules/06-dhan.md](../docs/modules/06-dhan.md)
- [docs/modules/07-guardian.md](../docs/modules/07-guardian.md)
- [docs/modules/08-activity.md](../docs/modules/08-activity.md)
- [tests/backend/test_module_boundaries.py](../tests/backend/test_module_boundaries.py)
- [docs/m4-m5-m6-audit.md](m4-m5-m6-audit.md)
