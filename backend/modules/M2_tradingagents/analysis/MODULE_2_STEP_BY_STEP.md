# Module 2 — AI Analysis: Step-by-Step Debugging

This guide covers the current TradeX integration with Tauric Research's TradingAgents v0.7.1. **TradeX Module 2 is an adapter and workflow around the external TradingAgents package; it is not a copied implementation of the upstream repository.** The upstream graph remains a separate dependency. TradeX owns candidate checks, analysis profiles, durable jobs, result persistence, retries, and normalization.

TradeX uses the bundled [TradingAgents source](../vendor/UPSTREAM.md). The [seed adapter](seed_provider.py) translates the manual stock result into the shared analysis contract. The [general provider](providers.py) handles the other registered research profiles.

## Run Module 2 safely

The manual runner starts with Module 1 in the same **temporary** database, then sends its persisted candidate to the public Module 2 service. By default, Module 2 uses a deterministic fake provider: there are no external data calls, LLM calls, API costs, Dhan calls, or order execution.

From PowerShell:

```powershell
cd "C:\Users\Satyam Kumar\Desktop\TradeX\backend"
$env:PYTHONPATH = (Resolve-Path '.test-deps').Path
python scripts/manual_tests/run_ai_analysis_manual.py RELIANCE
```

If Alembic and SQLAlchemy are installed in the selected Python environment, omit the `PYTHONPATH` line. Use `--help` for horizons and provider options:

```powershell
python scripts/manual_tests/run_ai_analysis_manual.py --help
python scripts/manual_tests/run_ai_analysis_manual.py RELIANCE TCS --horizon SWING
```

To select the real provider, both a command-line opt-in and interactive confirmation are required:

```powershell
python scripts/manual_tests/run_ai_analysis_manual.py RELIANCE --provider tradingagents --allow-external-provider-call
```

This may call paid LLM and external data APIs using the configured credentials. It does not submit broker orders. The runner stores TradingAgents files under the isolated `manual` environment beneath `TRADINGAGENTS_DATA_DIR`; inspect and clean those specific test artifacts deliberately if desired. Do not print or share provider credentials.

Both modes use a temporary SQLite database which is removed when the script exits. This runner does not use or modify `tradex.db`. Candidate, analysis, and idempotency IDs printed by the runner are temporary.

### Runner output

- **MODULE 1 RESPONSE** — the candidate batch that Module 2 is about to analyze.
- **MODULE 2 INPUT** — persisted candidate, typed `AnalysisRequest`, idempotency key, and selected provider mode.
- **MODULE 2 JOB RECEIPT** — initial analysis ID and status, normally `PENDING`.
- **PROVIDER INVOCATION (FAKE)** — only in fake mode; confirms ticker/date/horizon/profile passed into the provider without exposing configuration secrets.
- **MODULE 2 FINAL JOB STATUS** — final job status, attempts, timestamps, or sanitized failure.
- **MODULE 2 NORMALIZED RESULT** — raw TradingAgents-style rating preserved as `source_rating`, broad TradeX direction, report text, warnings, and profile/version.
- **MODULE 2 PERSISTENCE CHECK** — confirms the normalized result reloads from the temporary database.

If Module 1 rejects every symbol, Module 2 is not called. If the result has `direction=REVIEW`, that is a deliberate non-actionable fallback, not a BUY/SELL.

## TradeX Module 2 call flow

```mermaid
sequenceDiagram
    actor Tester
    participant Runner as run_ai_analysis_manual.py
    participant M1 as StockSelectionService
    participant CandidateDB as candidate_batches / stock_candidates
    participant M2 as AIAnalysisService
    participant Jobs as AnalysisJobManager
    participant RunDB as analysis_runs
    participant Provider as Fake or TradingAgentsProvider
    participant TA as TradingAgentsGraph v0.7.1

    Tester->>Runner: symbol(s), horizon, provider mode
    Runner->>Runner: create temporary DB and test trader
    Runner->>M1: create_candidates(request, owner_id=1)
    M1->>CandidateDB: persist accepted candidates and rejections
    M1-->>Runner: CandidateBatch
    Runner->>M2: request_analysis(AnalysisRequest, owner_id, idempotency_key)
    M2->>M2: validate provider, date, profile/horizon, candidate
    M2->>Jobs: submit durable idempotent request snapshot
    M2->>RunDB: create pending analysis run
    M2-->>Runner: AnalysisJobReceipt(PENDING)
    Runner->>M2: run_analysis_job(analysis_id)
    M2->>Jobs: process_next(handle_job, analysis_id)
    Jobs->>M2: handle_job(payload), mark RUNNING
    M2->>Provider: analyze(AnalysisProviderRequest)
    alt Fake mode
        Provider-->>M2: deterministic AnalysisProviderOutput
    else Explicit TradingAgents mode
        Provider->>TA: TradingAgentsGraph(selected_analysts, debug=False, config)
        Provider->>TA: propagate(analysis_ticker, date, asset_type=stock, portfolio)
        TA-->>Provider: graph state and source rating
        Provider-->>M2: extracted reports and preserved source rating
    end
    M2->>M2: normalize direction/reports/warnings
    M2->>RunDB: persist COMPLETED AnalysisResult
    M2->>Jobs: mark job COMPLETED
    M2-->>Runner: normalized AnalysisResult
    Runner->>M2: get_analysis(analysis_id, owner_id)
    M2-->>Runner: reloaded persisted result
```

## Exact functions/classes to follow

### A. Runner and Module 1 candidate

Open [`scripts/manual_tests/run_ai_analysis_manual.py`](../../../scripts/manual_tests/run_ai_analysis_manual.py).

1. `main()` parses the symbols, horizon, provider selection, and external-call opt-in.
2. `_run(...)` checks consent before selecting the real provider, finds the matching default profile, creates a temporary migrated database, and inserts a test trader.
3. It builds `SqlAlchemyCandidateRepository`, `LocalNseInstrumentResolver`, and `StockSelectionService`, then calls `create_candidates(...)`.
4. It stops before Module 2 if there is no accepted candidate; otherwise it builds a `AnalysisRequest` using the persisted `candidate_id`.

### B. Request acceptance and durable job

Follow [`AIAnalysisService.request_analysis`](./service.py) and then `_request_analysis(...)`.

1. Confirms `ProviderName.TRADING_AGENTS`, a non-empty bounded idempotency key, and a non-future analysis date.
2. Resolves the server-owned `(analysis_profile_key, analysis_profile_version)` and checks that its horizon matches the request.
3. Reloads the persisted candidate using the owner-scoped candidate service. It does not trust a candidate payload supplied by the caller.
4. Resolves optional portfolio context. This runner disables it by default.
5. Creates/reuses a durable job through `AnalysisJobManager.submit(...)` and persists the analysis run as `PENDING` through `SqlAlchemyAnalysisRunRepository.create_pending(...)`.
6. Returns `AnalysisJobReceipt`. A receipt is not the final result.

### C. Worker, provider call, normalization, and persistence

1. The runner invokes `AIAnalysisService.run_analysis_job(analysis_id)`. In the production app, the in-process `AnalysisJobWorker` calls the same handler after FastAPI startup.
2. `AnalysisJobManager.process_next(...)` claims the pending job and changes its status to `RUNNING`.
3. `AIAnalysisService.handle_job(...)` validates the stored request/candidate/profile payload, marks the result row `RUNNING`, and constructs `AnalysisProviderRequest`.
4. The injected provider's `analyze(...)` runs. The fake provider returns deterministic fixture output. The real provider performs the adapter steps below.
5. `_normalize_result(...)` retains the upstream rating in `source_rating`; `normalize_direction(...)` maps Buy/Overweight to `BULLISH`, Hold to `NEUTRAL`, Underweight/Sell to `BEARISH`, and missing/unrecognized values to `REVIEW`.
6. `SqlAlchemyAnalysisRunRepository.complete(...)` saves the typed result; the job manager then records `COMPLETED`.
7. `get_analysis(...)` reads the result again using the owner scope. Use this to verify that what was returned is actually persisted.

### D. TradingAgents adapter boundary

In [`providers.py`](./providers.py), `TradingAgentsProvider.analyze(...)` sends the blocking graph call to a worker thread. `_dependencies()` lazily imports the external package, its default config, graph class, and portfolio class. It rejects versions other than the pinned `0.7.1`.

`_analyze_sync(...)`:

1. Copies upstream `DEFAULT_CONFIG`; it does not mutate the upstream global config.
2. Applies TradeX profile fields for selected analyst teams, quick/deep providers and models, debate rounds, checkpointing, and TradeX-isolated cache/memory/report paths.
3. Converts a TradeX portfolio snapshot to upstream `PortfolioContext` only when one is present.
4. Constructs `TradingAgentsGraph(selected_analysts=..., debug=False, config=...)`.
5. Calls `graph.propagate(analysis_ticker, YYYY-MM-DD, asset_type="stock", portfolio=...)`.
6. Extracts known reports and the upstream source rating. If enabled, asks the graph to save its HTML report and persists only a relative path/checksum in the TradeX result.
7. Returns `AnalysisProviderOutput`; TradeX service handles job state, persistence, and its own normalized contract.

The exact upstream surface and behavior can evolve. TradeX pins a release and tests the adapter's expected graph constructor, `propagate` arguments, report extraction, and rating mapping with fake graph classes. The fake tests validate the adapter boundary but cannot prove that a live provider key works or that a live run succeeds.

### Current real-provider environment check

The terminal environment used for this guide has LangGraph `1.2.11`, while `requirements-tradingagents.txt` pins `1.2.19`. Importing the local v0.7.1 graph failed because `langgraph.prebuilt` did not provide `InjectedState`. Therefore the fake end-to-end run and adapter tests pass, but **a real TradingAgents graph run is not yet verified in this environment**. Use the project's intended virtual environment and install its pinned requirements before trying the real-provider option; do not upgrade a shared/global Python environment just for this check.

## How Module 2 connects to Modules 1 and 3

```mermaid
flowchart LR
    M1["M1 persisted Candidate<br/>candidate_id + analysis_ticker"]
    W12["StockSelectionAnalysisWorkflow<br/>owner / ticker checks"]
    M2["M2 AnalysisRequest<br/>job → provider → AnalysisResult"]
    W23["AnalysisDecisionWorkflow<br/>requires COMPLETED result"]
    M3["M3 DecisionEngineService<br/>fresh market + account snapshots"]
    M4["M4 ExecutionService<br/>only persisted approved intent"]

    M1 -->|"candidate ID"| W12 --> M2
    M2 -->|"normalized persisted AnalysisResult"| W23 --> M3
    M3 -->|"approved intent only"| M4
    M2 -. "never sends an order" .-> M4
```

The real Module 1 → Module 2 boundary is [`StockSelectionAnalysisWorkflow.request_candidate_analysis`](../../workflows/analysis.py). It confirms the request and candidate IDs match, loads the owner-scoped candidate, requires an analysis ticker, and calls `AIAnalysisService.request_analysis`. The Module 2 request is analysis configuration plus candidate ID; it does not carry an untrusted full candidate object.

Module 2 does not make decisions or place orders. The next boundary is [`AnalysisDecisionWorkflow.evaluate_entry`](../../workflows/decision.py), which requires a completed owner-scoped result and delegates deterministic risk/intent creation to Module 3. Module 3 remains independent of TradingAgents.

## Debug in VS Code

Run the runner in fake mode first and set breakpoints in this order:

1. `scripts/manual_tests/run_ai_analysis_manual.py` → `_run`
2. `modules/M1_stock_selection/service.py` → `create_candidates`
3. `modules/M2_tradingagents/analysis/service.py` → `_request_analysis`
4. `modules/M2_tradingagents/jobs/service.py` → `submit` and `process_next`
5. `modules/M2_tradingagents/analysis/service.py` → `handle_job`
6. `modules/M2_tradingagents/analysis/providers.py` → `analyze` and `_analyze_sync`
7. `modules/M2_tradingagents/analysis/service.py` → `_normalize_result`
8. `modules/M2_tradingagents/analysis/repository.py` → `complete` and `get`

Watch these values: `candidate.instrument.analysis_ticker`, profile key/version, selected analysts, analysis date, job ID/status/attempt count, `AnalysisProviderRequest`, provider output `source_rating`, normalized direction, warnings, and reloaded result. Do not watch/dump `DEFAULT_CONFIG` wholesale because it can contain credentials.

For unit-test debugging, run:

```powershell
python -m pytest modules/M2_tradingagents/analysis/tests -q
```

Open `tests/test_service.py` for job lifecycle/failure behavior and `tests/test_provider.py` for adapter mapping/report behavior. Tests use temporary SQLite and fakes.

## Upstream parity: what “similar” means here

| TradingAgents v0.7.1 behavior | TradeX adapter behavior |
|---|---|
| Uses the upstream `TradingAgentsGraph` and selected analyst graph | Same external graph class is instantiated by `TradingAgentsProvider`; analyst selection comes from a versioned TradeX profile |
| `propagate(ticker, date, asset_type, portfolio)` runs the research graph | Adapter passes the persisted candidate ticker, requested date, `asset_type="stock"`, and optional portfolio |
| Upstream config selects models/providers, graph depth, caches and memory | TradeX copies upstream defaults and overrides the profile's model/debate settings plus TradeX-specific storage paths |
| Upstream returns graph state and a rating | Adapter extracts known reports and preserves the raw rating; TradeX normalizes it into its `AnalysisResult` |
| Upstream CLI, graph tools, backtesting and report workflows | Not all upstream product surfaces are exposed through Module 2; TradeX currently focuses on the application analysis job/provider/result path |

This is integration compatibility, not a promise of byte-for-byte identical reports or predictions. Results depend on provider/model versions, data availability, config, analyst selection, and run date. TradeX's fake tests validate the contract, not market accuracy, investment quality, or profitability.
