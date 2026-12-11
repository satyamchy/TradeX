# TradeX architecture and evidence
The product is a modular Python backend for supervised equity paper trading. A stock is a research input. A trade requires a separate risk decision, a persisted intent and confirmed execution. The API is composed in app/application.py. modules/pipeline/runtime.py constructs the services and worker. modules/contracts.py defines cross-module payloads.

| Module and entry | Input and processing | Output and durable state | Providers, failure behavior and operating limit |
|---|---|---|---|
| M1_stock_selection/service.py - StockSelectionService.create_candidates | Manual NSE stock list; normalize, deduplicate, resolve instrument | CandidateBatch, stock_candidates and candidate_batches | Local instrument master; invalid names receive individual rejection codes. Ranking is a separate read-only service. |
| M2_tradingagents/analysis/service.py - AIAnalysisService.request_analysis and handle_job | Candidate, profile, date; queue job, run TradingAgents, normalize rating | AnalysisResult, analysis_jobs and analysis_runs | Configured LLMs, daily Yahoo/Dhan and analyst data. Worker bounds retries, counts provider-reported usage and persists failures. Missing data can force REVIEW. |
| M3_decision_engine/service.py - DecisionEngineService.evaluate_entry/evaluate_exit | Completed research or exit trigger plus fresh market/account snapshot; check limits and size | DecisionResult, trade_decisions, approved_order_intents | Injected market and account providers. Stale snapshots, zero size and risk limits block approval. An approved entry carries a stop, target and quantity. |
| M4_execution/service.py - ExecutionService.execute_order/reconcile_order | Persisted approved intent and execution mode; reserve idempotency key before submitting | ExecutionResult, execution_orders and execution_order_events | brokers.py adapts TradingGateway. Paper fills use the paper ledger; Dhan integration uses an SDK/API. Uncertain submission keeps its reservation for polling. No amendment service. |
| M5_position_monitoring/service.py - PositionMonitoringService.evaluate | Confirmed quantity, average fill, observed price and monitor rules | Hold, unavailable data or exit candidate; position_monitor_triggers | Market/position adapters feed the pure rules. A trigger goes through M3 exit approval and M4 sell execution. Paper reassessment is explicitly invoked. |
| M6_activity/events.py, store.py, performance.py, router.py | Scoped service events enter a bounded queue; background writer batches metadata into SQLite | Activity timeline and token usage; historical comparisons join analysis, decisions, intents and actual fills | Read-only evaluation. Delivery can lose events; the source-record view survives telemetry outages. Missing confidence remains unknown. |

## Complete architecture

```mermaid
flowchart LR
 M1 --> M2 --> M3 --> M4 --> M5
 M5 -->|exit candidate| M3
 M1 -.-> M6
 M2 -.-> M6
 M3 -.-> M6
 M4 -.-> M6
 M5 -.-> M6
```

## Implemented and planned research paths

```mermaid
flowchart LR
 Stock --> Tools --> Analysts --> Debates --> Rating --> Risk
 Stock -. planned .-> Aggregation -.-> detailed_report -.-> SingleLLM -.-> Risk
```

## Module 6

```mermaid
flowchart LR
 Events --> Queue --> Writer --> ActivityDB --> Timeline
 Fills --> Evaluation
 Analysis --> Evaluation
 ActivityDB --> Evaluation
```

## Durable relationships

```mermaid
flowchart LR
 Batch --> Candidate --> AnalysisRun
 Job -->|analysis ID| AnalysisRun
 AnalysisRun --> Decision --> Intent --> Order --> OrderEvent
 Intent -->|position ID| Trigger --> ExitDecision --> ExitIntent --> ExitOrder
```

## Order uncertainty

```mermaid
flowchart TD
 Submit --> Reserved --> Broker
 Broker -->|confirmed| Fill
 Broker -->|timeout| Unknown --> Reconcile
 Reconcile -->|still uncertain| Unknown
 Reconcile -->|confirmed| Fill
```

## One stock from seed to closure

```mermaid
sequenceDiagram
 actor Trader
 Trader->>M1: Select or manually seed stock
 M1->>M2: Candidate ID
 M2->>M3: Completed analysis on advance
 M3->>M4: Approved entry intent
 M4->>M5: Confirmed position on reassessment
 M5->>M3: Exit candidate
 M3->>M4: Approved sell intent
 M4-->>Trader: Confirmed fills and realized result
 Trader->>M6: Retrieve timeline and performance
```

The [module-by-module implementation diagrams and contract walkthrough](../modules/MODULE_FLOW_AND_MANUAL_TESTING.md) give individual M1-M5 graphs, entry points, identifiers and breakpoints. The [M6 reference](../modules/M6_activity/README.md) specifies event retention, API filters, performance formulas and the INTRADAY feature audit. The [testing guide](TRADEX_TESTING_GUIDE.md) gives independent module checks and linked workflow requests.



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

