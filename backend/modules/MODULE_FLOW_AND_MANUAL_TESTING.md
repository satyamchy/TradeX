# TradeX Module Flow and Manual Testing Guide

## Start with a manual stock

Run these commands from `backend/`. Edit `modules/M2_tradingagents/analysis/manual_seed.json` to pick the NSE stock. The research CLI runs TradingAgents and prints the full result.

```powershell
.\.venv\Scripts\python.exe main.py --seed modules/M2_tradingagents/analysis/manual_seed.json
```

For the linked M2 through M5 lifecycle, start the API and submit the same JSON directly. Running the research CLI first is optional. The API submission starts its own model run.

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.application:app
```

Use `/docs` to log in as a trader. On a fresh database, set `ADMIN_PASSWORD` locally, log in as the initial admin, create a trader with `POST /api/v1/users`, then log in as that trader.

| API call | What it does |
| --- | --- |
| `POST /api/v1/paper/workflows` | Paste the seed JSON and set an `Idempotency-Key`. Saves a candidate and queues the light research profile. Reuse the key for a retry. |
| `GET /api/v1/paper/workflows/{analysis_id}` | Read progress and the normalized research result. |
| `POST /api/v1/paper/workflows/{analysis_id}/advance` | M3 checks the completed research against current Dhan quotes and the paper account. M4 executes an approved intent. |
| `POST /api/v1/paper/orders/{order_id}/reconcile` | Refresh the status of an uncertain or partially filled order. |
| `POST /api/v1/paper/positions/{symbol}/reassess` | M5 evaluates the confirmed position. A trigger returns to M3 for exit approval and M4 for the paper sell. |

The seed accepts `symbol`, `exchange` (NSE) and optional `security_id`. With a local master, a conflicting ID is rejected. Without a mapped or supplied ID the stock can be researched, and M3 blocks entry. M3 also needs a fresh positive quote from the configured Dhan data account. Entry advancement and monitoring each require an explicit request.

`INTRADAY_LIGHT` runs the market analyst with a two-round analyst tool limit. Bull/bear and risk debates still run. M2 preserves the full research and the effective rating, including a forced REVIEW. M3 evaluates it with deterministic rules. The CLI accepts `--profile INTRADAY` for broader coverage. Compare `reported_tokens.total_tokens` on the same stock and analysis date. Counts cover calls for which the model supplied usage metadata. A null value means usage was unavailable.

## Where to modify the flow

| Responsibility | Code under `modules/` |
| --- | --- |
| Manual input and M2 result conversion | `M2_tradingagents/analysis/manual_seed.py`, `seed_store.py`, `seed_provider.py` |
| M2 to M3 | `M3_decision_engine/handoff.py` |
| Approved M3 intent to M4 execution | `M4_execution/handoff.py`, `service.py`, `brokers.py`, `gateways/` |
| Confirmed fill to M5 | `M5_position_monitoring/handoff.py`, `rules.py`, `service.py` |
| M5 trigger to M3 and M4 | `M5_position_monitoring/exits.py` |
| Shared payloads and wiring | `contracts.py`, `pipeline/composition.py`, `pipeline/paper_trading.py` |

To insert a step between modules, wrap the receiving handoff in `pipeline/composition.py`. The pointers under `app/workflows/` support older callers. The separate legacy scheduler and its order routes can be enabled in paper mode with `LEGACY_PAPER_AUTOMATION=true`.

## Five-module overview

```mermaid
flowchart TD
    User["Trader / test input"]
    M1["M1 Stock Selection<br/>normalize, validate, resolve NSE instrument"]
    M1DB[("candidate_batches<br/>stock_candidates")]
    M2W["StockSelectionAnalysisWorkflow<br/>owner and analysis-ticker checks"]
    M2["M2 AI Analysis<br/>profile, durable job, provider, normalized result"]
    M2DB[("analysis jobs<br/>analysis_runs")]
    M3W["AnalysisDecisionWorkflow"]
    M3["M3 Decision Engine<br/>deterministic strategy and risk checks"]
    M3DB[("decisions<br/>approved order intents")]
    M4W["DecisionExecutionWorkflow"]
    M4["M4 Execution<br/>validate, idempotency, broker submit/reconcile"]
    M4DB[("executions<br/>fill/event history")]
    Position["Confirmed open-position snapshot"]
    M5W["ExecutionPositionWorkflow"]
    M5["M5 Position Monitoring<br/>freshness, stop/target/square-off"]
    M5DB[("deduplicated exit triggers")]
    ExitW["PositionExitWorkflow"]
    ExitDecision["M3 evaluates exit<br/>from confirmed quantity"]
    ExitExecution["M4 executes approved sell intent"]

    User --> M1
    M1 --> M1DB
    M1 -->|"persisted candidate ID"| M2W
    M2W --> M2
    M2 --> M2DB
    M2DB -->|"completed normalized result"| M3W
    M3W --> M3
    M3 --> M3DB
    M3DB -->|"approved intent only"| M4W
    M4W --> M4
    M4 --> M4DB
    M4DB -->|"reconcile fills first"| Position
    Position --> M5W
    M5W --> M5
    M5 --> M5DB
    M5DB -->|"new EXIT_CANDIDATE only"| ExitW
    ExitW --> ExitDecision
    ExitDecision -->|"SELL_APPROVED + persisted intent"| ExitExecution
    ExitExecution --> M4
    
    M2 -. "research only; no order permission" .-> M4
```

## Each module as a pipeline

These are the internal service pipelines. The workflow row after each module shows the separate cross-module handoff; one module does not secretly call the next module's service.

### Module 1 — Stock Selection

```mermaid
flowchart LR
    I["CreateCandidatesRequest<br/>mode, symbols, horizon, exchange"]
    V["StockSelectionService.create_candidates"]
    N["_normalize_symbol<br/>trim, uppercase, suffix/syntax"]
    R["LocalNseInstrumentResolver.resolve"]
    P["Build Candidate or CandidateRejection"]
    B["Build CandidateBatch<br/>COMPLETED / PARTIAL / REJECTED"]
    DB[("SqlAlchemyCandidateRepository<br/>candidate_batches + stock_candidates")]
    O["CandidateBatch response"]
    H["M1→M2 workflow receives candidate_id"]
    I --> V --> N --> R --> P --> B --> DB --> O --> H
```

**Transfer to Module 2:** the workflow passes a candidate ID plus an `AnalysisRequest`. The candidate row is reloaded from storage; the full candidate object is not trusted from a caller's request.

### Module 2 — AI Analysis

```mermaid
flowchart LR
    I["AnalysisRequest<br/>candidate_id, provider, date, horizon, profile version"]
    V["AIAnalysisService._request_analysis<br/>validate and resolve profile"]
    C["Owner-scoped candidate lookup"]
    J["AnalysisJobManager.submit<br/>persist idempotent PENDING job"]
    A["AnalysisRunRepository.create_pending"]
    W["Worker claims job<br/>PENDING → RUNNING"]
    Q["AIAnalysisService.handle_job<br/>AnalysisProviderRequest"]
    P["AnalysisProvider.analyze"]
    TA["TradingAgentsProvider<br/>graph.propagate(ticker, date, stock, portfolio)"]
    N["_normalize_result<br/>rating, direction, reports, warnings"]
    DB[("analysis_runs.result_json")]
    O["AnalysisResult + COMPLETED job"]
    I --> V --> C --> J --> A --> W --> Q --> P --> TA --> N --> DB --> O
```

The provider stage is replaceable: tests/manual safe runs inject a fake provider. Real TradingAgents is an external, separately controlled provider call.

### Module 3 — Decision & Risk Engine

```mermaid
flowchart LR
    I["EvaluateTradeRequest<br/>analysis_id + strategy_key"]
    A["Load completed AnalysisResult"]
    C["Load linked Candidate"]
    S["Fetch MarketSnapshot + AccountRiskSnapshot"]
    X["Build DecisionEvaluationContext"]
    G["Freshness, signal, instrument,<br/>position and risk guards"]
    Z["Decimal position sizing and caps"]
    D["DecisionResult<br/>BUY_APPROVED / HOLD / REJECTED / REVIEW"]
    T{"All required checks pass?"}
    O["Create ApprovedOrderIntent"]
    DB[("DecisionRepository<br/>decision + optional intent")]
    I --> A --> C --> S --> X --> G --> Z --> T
    T -->|"yes"| O --> D
    T -->|"no"| D
    D --> DB
```

For entry decisions, Module 3 gets the persisted analysis and candidate itself, then obtains current market/account snapshots through injected providers. For exits, it consumes an `ExitEvaluationRequest` and does not require AI analysis.

### Module 4 — Trade Execution

```mermaid
flowchart LR
    I["ExecutionRequest<br/>order_intent_id + PAPER/LIVE mode"]
    L["Load persisted approved intent"]
    V["Revalidate status, expiry,<br/>fields and execution mode"]
    K["Reserve idempotency key"]
    B["BrokerAdapter.submit"]
    U["Map BrokerOrderUpdate"]
    DB[("ExecutionRepository<br/>order state + event history")]
    R["reconcile_order / status / cancel"]
    O["ExecutionResult<br/>status + filled/remaining quantities"]
    I --> L --> V --> K --> B --> U --> DB --> O
    O --> R --> B
```

The workflow supplies the decision ID; it confirms that the decision has a persisted approved intent before building the `ExecutionRequest`. Unknown submission outcomes keep their reservation and require reconciliation rather than blind resubmission.

### Module 5 — Position Monitoring

```mermaid
flowchart LR
    E["Reconciled execution order_id"]
    R["ExecutionPositionWorkflow.reconcile_order"]
    I["Load matching approved intent"]
    F{"Confirmed fill quantity > 0?"}
    P["Fetch confirmed open position"]
    M["Build PositionMonitorInput<br/>position + quote + MonitorRules"]
    S["PositionMonitoringService.evaluate"]
    C["HOLD / DATA_UNAVAILABLE / EXIT_CANDIDATE"]
    D["TriggerRepository deduplicates by<br/>position + reason + rules version"]
    O["PositionEvaluation<br/>trigger_id + exit_quantity"]
    E --> R --> I --> F
    F -->|"yes"| P --> M --> S --> C --> D --> O
    F -->|"no"| X["Not ready for monitoring"]
```

Module 5 receives quote/position/rule snapshots from its caller; it does not fetch them itself. A new exit candidate is handed to `PositionExitWorkflow`, which bounds quantity and asks Module 3 to approve before Module 4 is called.

## What data crosses each module boundary?

| Boundary | Caller → receiver | Data passed | Receiver output / next transfer |
|---|---|---|---|
| Caller → M1 | API or workflow → `create_candidates` | `CreateCandidatesRequest`: selection mode, list of symbols, horizon, exchange | `CandidateBatch`: batch ID/status, accepted candidate records, rejected symbols/reasons |
| M1 → M2 | `StockSelectionAnalysisWorkflow` → `AIAnalysisService.request_analysis` | Candidate UUID, `AnalysisRequest` (`candidate_id`, provider, analysis date, horizon, profile key/version, options), owner ID, idempotency key. Workflow also reloads the full candidate by ID. | `AnalysisJobReceipt`: analysis ID, candidate ID, initial status/provider |
| M2 provider boundary | `AIAnalysisService.handle_job` → provider `analyze` | `AnalysisProviderRequest`: analysis/candidate IDs, persisted `Instrument` including analysis ticker, date, horizon, resolved profile, optional trusted portfolio snapshot, warnings | `AnalysisProviderOutput`: upstream version, source rating, report text, warnings, artifacts |
| M2 → M3 | `AnalysisDecisionWorkflow` → `DecisionEngineService.evaluate_entry` | Analysis UUID and strategy key; M3 then loads the completed owner-scoped `AnalysisResult` and linked candidate itself | `DecisionResult`: status, reason codes, explanation, optional approved intent |
| M3 → M4 | `DecisionExecutionWorkflow` → `ExecutionService.execute_order` | `ExecutionRequest`: persisted approved intent ID and execution mode; M4 then reloads and revalidates the intent | `ExecutionResult`: TradeX order ID, broker/order IDs, status, requested/filled/remaining quantity, average fill price |
| M4 → M5 | `ExecutionPositionWorkflow.evaluate_reconciled_execution` → monitor service | Order UUID; workflow reconciles order, loads intent, requires a confirmed fill, fetches confirmed position, then passes `PositionMonitorInput` (position ID/symbol/confirmed quantity/average/open time/status, market observation, monitor rules) | `PositionEvaluation`: action, trigger reason/ID, confirmed exit quantity, deduplication flag |
| M5 → M3 | `PositionExitWorkflow` → `DecisionEngineService.evaluate_exit` | New `PositionEvaluation` plus security ID, confirmed open quantity, average price, strategy key/version; workflow rejects duplicates and bounds quantity | Exit `DecisionResult`; on approval it contains a persisted SELL `ApprovedOrderIntent` |
| Exit M3 → M4 | `PositionExitWorkflow` → `DecisionExecutionWorkflow` → execution service | Approved decision ID and PAPER mode; workflow reloads persisted intent | Closing `ExecutionResult`, reconciled separately before considering the position closed |

### Identifier chain for one run

Capture these IDs from output/logs to follow the same business action across persistence:

`batch_id → candidate_id → analysis_id → decision_id → order_intent_id → tradeai_order_id / broker_order_id → position_id → trigger_id → exit decision_id / exit order ID`

Some stages may not happen: rejected candidates have no `candidate_id`; a HOLD/rejected Module 3 result has no executable intent; an unfilled order does not create a confirmed position; no trigger means no exit decision. Do not equate IDs with each other even if one request references the previous stage's ID.

### Per-run transfer tracking worksheet

Copy this table when following a test. Use the actual Pydantic response fields; do not paste API keys or full provider configuration here.

| Stage | Run ID(s) to record | Input source | Key input values | Output/status | Persisted where? |
|---|---|---|---|---|---|
| M1 selection | batch ID, candidate ID(s) | symbols + `CreateCandidatesRequest` | selection mode, exchange, horizon | candidate records and rejections | `candidate_batches`, `stock_candidates` |
| M1 → M2 | candidate ID, idempotency key | saved candidate + `AnalysisRequest` | candidate ID, analysis date, profile key/version | job receipt/status | analysis job record |
| M2 analysis | analysis ID | stored job payload + provider request | analysis ticker/date, analysts, provider output rating | normalized `AnalysisResult` | `analysis_runs` + job status |
| M2 → M3 | analysis ID, decision ID | completed result + strategy key | result direction, market/account capture times | decision status/reason codes/intent ID | decision records and optional intent |
| M3 → M4 | decision ID, order intent ID | approved decision | side, quantity, execution mode | execution status and order ID | execution records/events |
| M4 → M5 | TradeX order ID, position ID | reconciled fill + confirmed position | filled/confirmed quantity, quote timestamp | monitor action and trigger ID | position trigger records |
| M5 exit | trigger ID, exit decision/order IDs | new exit trigger + confirmed position | trigger reason, approved exit quantity | SELL approval/execution/reconciliation | decision and execution records |

### Trust and execution boundaries

- Module 1 fallback mappings can have an `analysis_ticker` but no broker `security_id`. They are `ANALYSIS_ONLY`; they are not executable candidates.
- Module 2 returns research. It does not create an order or authorize a trade.
- Module 3 is the only module that creates an `ApprovedOrderIntent`.
- Module 4 loads and revalidates that persisted approved intent. A submission response is not proof of a fill; reconcile before treating quantity as a position.
- Module 5 reads supplied confirmed position and market snapshots. It only returns `HOLD`, `DATA_UNAVAILABLE`, or `EXIT_CANDIDATE`.
- `workflows/` coordinates these transitions. Do not have a module call another module's private helper.

## What to read for each module

Read each module in this order: `README.md` → `schemas.py`/shared contracts → `service.py` → `repository.py` and `models.py` → provider/adapter → module tests. Then read its workflow caller.

| Module | Public service entry points | Inputs and outputs | Persistence / external boundary | Test files |
|---|---|---|---|---|
| **1. Stock Selection** | `StockSelectionService.create_candidates`, `get_candidate`, `list_candidates`, `rank_candidates` | `CreateCandidatesRequest` → `CandidateBatch`; accepted entries are `Candidate` records, while bad symbols appear in `rejections` | `instrument_master.py` resolves from local NSE CSV or limited NIFTY 50 fallback; `SqlAlchemyCandidateRepository` writes `candidate_batches` and `stock_candidates` | `modules/M1_stock_selection/tests/test_service.py`, `test_instrument_master.py`, `test_public_interface.py` |
| **2. AI Analysis** | `AIAnalysisService.request_analysis`, `run_analysis_job`, `handle_job`, `get_analysis`, `list_analyses` | `AnalysisRequest` → `AnalysisJobReceipt`; worker later produces normalized `AnalysisResult` | `AnalysisJobManager` persists/runs jobs; provider adapter in `providers.py`; `SqlAlchemyAnalysisRunRepository` writes `analysis_runs` | `modules/M2_tradingagents/analysis/tests/test_service.py`, `test_provider.py`, `test_profiles.py`, `test_public_interface.py` |
| **3. Decision Engine** | `DecisionEngineService.evaluate_entry`, `evaluate_exit`, `get_decision`, `get_approved_intent`, `list_decisions` | Entry: `EvaluateTradeRequest` plus owner-scoped analysis/candidate and injected market/account snapshots → `DecisionResult`; exit: `ExitEvaluationRequest` plus snapshots → decision | `SqlAlchemyDecisionRepository` persists decisions and approved intents; policy, market, and account providers are injected | `modules/M3_decision_engine/tests/test_service.py` |
| **4. Execution** | `ExecutionService.execute_order`, `get_order_status`, `list_orders`, `cancel_order`, `reconcile_order`, `reconcile_orders` | `ExecutionRequest` references an existing approved `order_intent_id` → `ExecutionResult` with requested/filled/remaining quantity and status | `SqlAlchemyExecutionRepository` persists reservations and events; `BrokerAdapter` is injected. `ExistingTradingGatewayAdapter` wraps the existing gateway | `modules/M4_execution/tests/test_service.py`, `test_gateway_adapter.py` |
| **5. Position Monitoring** | `PositionMonitoringService.evaluate`, `evaluate_open_positions` | `PositionMonitorInput` contains confirmed quantity, position state, market observation, and rules → `PositionEvaluation` | `TriggerRepository` records/deduplicates triggers; no market client, scheduler, broker, or AI provider is created here | `modules/M5_position_monitoring/tests/test_service.py` |

The typed boundary models shared by modules are in [`modules/contracts.py`](contracts.py). Module-specific models are in each module's `schemas.py`.

## How workflow calls connect the modules

| Boundary | Workflow implementation | What it checks/passes |
|---|---|---|
| M1 → M2 | [`workflows/analysis.py`](M2_tradingagents/analysis/handoff.py), `StockSelectionAnalysisWorkflow.request_candidate_analysis` | Candidate belongs to caller, request candidate ID matches, analysis ticker exists; then submits the typed request to Module 2 |
| M2 → M3 | [`workflows/decision.py`](M3_decision_engine/handoff.py), `AnalysisDecisionWorkflow.evaluate_entry` | Loads an owner-scoped completed result; delegates all trade/risk rules to Module 3 |
| M3 → M4 | [`workflows/execution.py`](M4_execution/handoff.py), `DecisionExecutionWorkflow.execute_decision` | Requires a persisted BUY/SELL-approved decision and matching persisted intent; then asks Module 4 to execute |
| M4 → M5 | [`workflows/monitoring.py`](M5_position_monitoring/handoff.py), `ExecutionPositionWorkflow.evaluate_reconciled_execution` | Reconciles order, requires confirmed fill, fetches the confirmed open position, then passes that snapshot to Module 5 |
| M5 → M3 → M4 | [`workflows/exits.py`](M5_position_monitoring/exits.py), `PositionExitWorkflow.process_exit_candidate` | Ignores old/deduplicated triggers; bounds requested exit quantity to confirmed quantity; sends the exit to Module 3 and only executes a SELL-approved intent |

## Where to put breakpoints and inspect values

Use the public service entry point, then step into its injected dependencies. Good first breakpoints:

1. **M1:** `service.py` → `create_candidates`; inspect normalized symbol, resolver result, `CandidateBatch`, then step into `repository.py` → `create_batch`.
2. **M2:** `service.py` → `request_analysis`, then `run_analysis_job`/`handle_job`; inspect the registered profile, job payload/status, `AnalysisProviderRequest`, and normalized result. Use a fake provider in tests.
3. **M3:** `service.py` → `evaluate_entry` or `evaluate_exit`; inspect the analysis, candidate, market/account snapshots, rejection reason codes, calculated quantity, and optional `order_intent`.
4. **M4:** `service.py` → `execute_order`; inspect the loaded approved intent, validation, idempotency reservation, adapter result, and then `reconcile_order`.
5. **M5:** `service.py` → `evaluate`; inspect confirmed quantity, quote timestamp, rules, trigger reason, and `is_new_trigger`.
6. **Cross-module:** set breakpoints in the matching workflow method in the table above. These functions are the integration layer; they are not substitutes for module business logic.

VS Code: open the relevant test file, set a breakpoint, select the backend Python interpreter, and use **Python: Debug Test** on the test function. Tests use fixtures from each module's `tests/conftest.py`; those fixtures create migrated temporary SQLite databases and fake dependencies.

## Safe manual test sequence

Run commands from `backend/`. If the active environment does not contain Alembic/SQLAlchemy and this checkout's test-only dependencies are available, set the path first:

```powershell
$env:PYTHONPATH = (Resolve-Path '.test-deps').Path
```

Run a module's focused tests before moving to the next module:

```powershell
python -m pytest modules/M1_stock_selection/tests -q
python -m pytest modules/M2_tradingagents/analysis/tests -q
python -m pytest modules/M3_decision_engine/tests -q
python -m pytest modules/M4_execution/tests -q
python -m pytest modules/M5_position_monitoring/tests -q
```

Each command is independent. For manual observation, open the named test and change its fixture input or add a new `test_manual_...` case next to it; do not make test code use `tradex.db`. The test suites already cover normalization/rejections, provider failures and retries, risk rejection/sizing, broker fill states/idempotency, and monitor triggers/deduplication. Use the existing `conftest.py` instead of building another app or schema initializer.

For a manual printed view of the Module 1 result and a Module 2 request preview:

```powershell
python scripts/manual_tests/run_stock_selection_handoff.py RELIANCE TCS INFY NOTASYMBOL
```

This runner uses a temporary DB and prints the request preview without submitting it. The generated candidate IDs are temporary.

For a complete Module 1 → Module 2 job run with a deterministic fake provider and persisted normalized result:

```powershell
python scripts/manual_tests/run_ai_analysis_manual.py RELIANCE
```

Fake is the default and makes no external provider calls. The real TradingAgents mode requires an explicit CLI opt-in and interactive confirmation. See [Module 2 — Step-by-Step Debugging](M2_tradingagents/analysis/MODULE_2_STEP_BY_STEP.md) before attempting it; API/data-provider calls may incur cost.

### Test progressively, not all-at-once

1. Run each module's tests and understand its input/output before connecting boundaries.
2. Run M1 → M2 with the fake provider, then M2 → M3 with explicit fake market/account snapshots.
3. Exercise M3 → M4 only with an approved persisted fixture intent and a fake/paper broker.
4. Exercise M4 → M5 only after reconciliation confirms a fill; supply synthetic quote/rules.
5. Test the exit chain M5 → M3 → M4 with a new trigger, and separately test duplicate-trigger behavior.
6. The integrated fake-based paper lifecycle test is `tests/end_to_end/test_paper_lifecycle.py`; it uses temporary state and fake adapters. Keep live trading disabled and never point manual tests at the original runtime database.

Real TradingAgents calls may incur provider cost. They are not needed to understand or test the module contracts. Do not run live Dhan orders for module verification.

## Paper workflow API (optional integration surface)

The app's paper workflow routes are in [`app/api/v1/paper_trading.py`](../api/v1/paper_trading.py):

- `POST /api/v1/paper/workflows` starts the composed paper workflow.
- `GET /api/v1/paper/workflows/{analysis_id}` reads its stage and results.
- `POST /api/v1/paper/workflows/{analysis_id}/advance` advances analysis/decision/execution when ready.
- `POST /api/v1/paper/positions/{symbol}/reassess` monitors a position and routes a new exit candidate through approval and paper execution.

This is a higher-level integration test surface. For learning a single module, prefer its service tests; the routes use the application composition and owner authentication.
