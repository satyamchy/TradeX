# Module 1 — Stock Selection: Step-by-Step Run and Code Flow

This guide explains how to run Module 1 safely, follow each class/function call, inspect its response, and understand how later modules consume the saved candidate.

## Run Module 1 yourself

The simplest way is the manual runner. It calls Module 1's public service, prints the input and result, checks persistence, and prints the Module 2 request that could be made. It does **not** call Module 2, TradingAgents, Dhan, or any broker.

Open PowerShell and run:

```powershell
cd "C:\Users\Satyam Kumar\Desktop\TradeX\backend"
$env:PYTHONPATH = (Resolve-Path '.test-deps').Path
python scripts/manual_tests/run_stock_selection_handoff.py RELIANCE TCS INFY NOTASYMBOL
```

If Alembic and SQLAlchemy are installed in the active Python environment, omit the `$env:PYTHONPATH` line. The runner's available options are:

```powershell
python scripts/manual_tests/run_stock_selection_handoff.py --help
python scripts/manual_tests/run_stock_selection_handoff.py RELIANCE --horizon SWING
```

The runner creates a temporary SQLite database, applies migrations to it, and deletes it when it exits. Candidate IDs in the printed Module 2 preview therefore are examples only; they cannot be used by the running TradeX application. The runner uses `INSTRUMENT_MASTER_PATH` if that local CSV exists; otherwise it falls back to the built-in NIFTY 50 universe. With fallback mappings candidates have no Dhan security ID and are `ANALYSIS_ONLY`.

### What the printed sections mean

- **MODULE 1 INPUT** — the validated `CreateCandidatesRequest`.
- **MODULE 1 RESPONSE** — the `CandidateBatch`: batch status, accepted candidates, and per-symbol rejections.
- **MODULE 1 PERSISTENCE CHECK** — number of candidate rows reloaded from the temporary database.
- **MODULE 1 CANDIDATE SELECTED FOR MODULE 2** — complete persisted candidate record, including the temporary candidate ID.
- **MODULE 2 REQUEST PREVIEW (... NOT SUBMITTED)** — typed `AnalysisRequest`, endpoint, and an example idempotency key. No request is sent.

For example, `RELIANCE`, `TCS`, `INFY`, and `NOTASYMBOL` normally produce three candidates and one `UNKNOWN_SYMBOL` rejection if the fallback universe is being used.

## Module 1 call sequence

The runner's setup/output code is in [`scripts/manual_tests/run_stock_selection_handoff.py`](../../../scripts/manual_tests/run_stock_selection_handoff.py). The core Module 1 call is `StockSelectionService.create_candidates`; the runner injects a temporary SQLAlchemy repository and the local instrument resolver.

```mermaid
sequenceDiagram
    actor Tester
    participant Runner as run_stock_selection_handoff.py
    participant Request as CreateCandidatesRequest
    participant Service as StockSelectionService
    participant Resolver as LocalNseInstrumentResolver
    participant Repository as SqlAlchemyCandidateRepository
    participant DB as Temporary SQLite

    Tester->>Runner: symbols + optional horizon
    Runner->>DB: migrate_database(temp path)
    Runner->>Repository: construct with temporary session factory
    Runner->>Resolver: construct with configured local CSV path
    Runner->>Request: validate selection mode, symbols, horizon, exchange
    Runner->>Service: create_candidates(request, owner_id=None)
    Service->>Service: _normalize_symbol for each symbol
    Service->>Resolver: resolve(normalized symbol, NSE)
    Resolver-->>Service: InstrumentResolution or unknown/ambiguous error
    Service->>Service: validate mapping; create Candidate and rejection records
    Service->>Repository: create_batch(batch, submitted symbols, owner, exchange, horizon)
    Repository->>DB: insert candidate_batches and accepted stock_candidates in one transaction
    Service-->>Runner: CandidateBatch
    Runner->>Repository: list_candidates to confirm saved rows
    Repository->>DB: select saved candidates
    Runner-->>Tester: print input, response, persistence count, Module 2 request preview
```

### Function-by-function walkthrough

1. **`main()`** in the [manual runner](../../../scripts/manual_tests/run_stock_selection_handoff.py) parses symbols and optional horizon, then calls `_run(...)`.
2. **`_run(symbols, horizon)`** finds the default registered analysis profile for that horizon and creates a `CreateCandidatesRequest` with `selection_mode=MANUAL` and `exchange=NSE`.
3. It creates a **temporary directory and SQLite database**, then calls `migrate_database(...)`. This is isolated from `tradex.db`.
4. It constructs **`SqlAlchemyCandidateRepository`** using the temporary session factory and **`LocalNseInstrumentResolver`** using the configured instrument-master path.
5. It constructs **`StockSelectionService(repository, resolver)`** and awaits **`create_candidates(request)`**.
6. **`create_candidates()`** adds a stock-selection log context and calls the synchronous internal **`_create_candidates()`**; the context is reset even on failure.
7. **`_create_candidates()`** rejects unsupported selection modes/exchanges, creates a batch ID and timestamp, then handles each symbol:
   - `_normalize_symbol()` trims whitespace, uppercases, allows a trailing `.NS`, rejects `.BO` and invalid punctuation/embedded whitespace.
   - A normalized duplicate within the request is added to the rejection list.
   - `instrument_resolver.resolve(symbol, "NSE")` maps the instrument. Ambiguous symbols become per-symbol rejections. A malformed/unreadable master fails the request closed.
   - An unknown symbol becomes an `UNKNOWN_SYMBOL` rejection. A valid resolution becomes a `Candidate`. Candidates without a `security_id` are marked `ANALYSIS_ONLY`; with a security ID they are `VALID`.
   - The batch status is `COMPLETED` if all symbols were accepted, `PARTIAL` if accepted and rejected symbols are mixed, or `REJECTED` if none were accepted.
8. **`SqlAlchemyCandidateRepository.create_batch()`** writes the batch audit record (including rejected symbols/reasons) and accepted candidate rows in one transaction.
9. The runner calls **`list_candidates()`** and the repository reloads saved rows, then the runner prints the response and persistence count.
10. For each accepted candidate, the runner builds a typed **`AnalysisRequest`** from the candidate ID, current date in Asia/Kolkata, chosen horizon and matching profile version. It prints this as a preview only.

The public service interface is re-exported by [`__init__.py`](./__init__.py). Request/response types are declared in [`schemas.py`](./schemas.py) and [`app/shared/contracts.py`](../../shared/contracts.py).

## Module 1 → Module 2: real application connection

The manual runner intentionally stops before Module 2. In the application, the connection is through [`StockSelectionAnalysisWorkflow`](../../workflows/analysis.py), not by Module 1 calling Module 2 internally.

```mermaid
sequenceDiagram
    actor Trader
    participant API as POST /api/v1/analysis/jobs
    participant Workflow as StockSelectionAnalysisWorkflow
    participant M1 as StockSelectionService
    participant M2 as AIAnalysisService
    participant Jobs as AnalysisJobManager / worker
    participant Provider as Analysis provider

    Trader->>API: AnalysisRequest(candidate_id, profile, date) + Idempotency-Key
    API->>Workflow: request_candidate_analysis(candidate_id, request, owner_id, key)
    Workflow->>Workflow: verify request.candidate_id equals path/body candidate ID
    Workflow->>M1: get_candidate(candidate_id, owner_id)
    M1-->>Workflow: owner-scoped persisted Candidate
    Workflow->>Workflow: require a non-empty candidate.instrument.analysis_ticker
    Workflow->>M2: request_analysis(request, owner_id, idempotency_key)
    M2->>M2: validate provider, date, profile/horizon, and candidate
    M2->>Jobs: persist idempotent analysis job and request snapshot
    M2-->>API: AnalysisJobReceipt (typically PENDING)
    Jobs->>M2: worker calls handle_job(payload)
    M2->>Provider: analyze(AnalysisProviderRequest)
    Provider-->>M2: provider output
    M2->>M2: normalize output and persist AnalysisResult
    Trader->>API: GET /api/v1/analysis/jobs/{analysis_id}
    Trader->>API: GET /api/v1/analysis/results/{analysis_id}
```

The Module 2 request carries the candidate ID and analysis settings; it does not trust a candidate object sent by a client. Module 2 loads the persisted candidate through its injected candidate lookup and uses that record's `instrument.analysis_ticker`. To run this real API path, the candidate must exist in the application's database and be owned by the authenticated trader. The runner's temporary candidate does not satisfy that requirement after the runner exits.

Relevant code:

- [`api/v1/stock_selection.py`](../../api/v1/stock_selection.py): authenticated create/list/get candidate routes.
- [`api/v1/analysis_jobs.py`](../../api/v1/analysis_jobs.py): analysis job submission/status/result routes.
- [`workflows/analysis.py`](../../workflows/analysis.py): checks candidate/request identity, owner-scoped candidate lookup, and analysis ticker before calling Module 2.
- [`modules/ai_analysis/service.py`](../ai_analysis/service.py): validates profile/provider/request, stores the job, calls provider from the worker, and persists the normalized result.
- [`application.py`](../../application.py): composes the services and starts the in-process analysis worker.

The actual analysis worker can invoke an external provider and incur cost. Use module tests and fake providers for learning/testing unless you deliberately intend to run a controlled real-provider call.

## How later modules connect

```mermaid
flowchart LR
    M1["M1 StockSelectionService<br/>persist Candidate"]
    W12["StockSelectionAnalysisWorkflow"]
    M2["M2 AIAnalysisService<br/>AnalysisJobReceipt → AnalysisResult"]
    W23["AnalysisDecisionWorkflow"]
    M3["M3 DecisionEngineService<br/>DecisionResult + optional ApprovedOrderIntent"]
    W34["DecisionExecutionWorkflow"]
    M4["M4 ExecutionService<br/>ExecutionResult"]
    W45["ExecutionPositionWorkflow"]
    M5["M5 PositionMonitoringService<br/>PositionEvaluation"]
    WX["PositionExitWorkflow"]

    M1 --> W12 --> M2 --> W23 --> M3 --> W34 --> M4 --> W45 --> M5
    M5 -->|"new EXIT_CANDIDATE"| WX
    WX -->|"evaluate_exit"| M3
    M3 -->|"SELL_APPROVED intent only"| WX
    WX -->|"execute approved decision"| M4
```

- **M2 → M3:** `AnalysisDecisionWorkflow.evaluate_entry()` loads a completed, owner-scoped `AnalysisResult` and calls Module 3. Module 3 independently gets the candidate plus fresh market/account snapshots. Only Module 3 can create an approved intent.
- **M3 → M4:** `DecisionExecutionWorkflow.execute_decision()` verifies a persisted BUY/SELL-approved decision and matching order intent before calling Module 4.
- **M4 → M5:** `ExecutionPositionWorkflow.evaluate_reconciled_execution()` reconciles first, requires a confirmed fill, fetches the confirmed open position, and then passes a snapshot to Module 5.
- **M5 → M3 → M4:** `PositionExitWorkflow.process_exit_candidate()` ignores duplicate triggers, bounds quantity by confirmed open quantity, asks Module 3 to approve the exit, and calls Module 4 only for an approved sell intent.

All cross-module orchestration lives under [`app/workflows/`](../../workflows/). A module should not call another module's private helper.

## Tests and debugging Module 1

Run the focused tests from `backend/`:

```powershell
$env:PYTHONPATH = (Resolve-Path '.test-deps').Path
python -m pytest modules/M1_stock_selection/tests -q
```

In VS Code, open [`tests/test_service.py`](./tests/test_service.py), choose **Python: Debug Test**, and set breakpoints in:

1. `StockSelectionService.create_candidates`
2. `StockSelectionService._create_candidates`
3. `_normalize_symbol`
4. `LocalNseInstrumentResolver.resolve`
5. `SqlAlchemyCandidateRepository.create_batch`
6. the return/output code in the manual runner

The tests use temporary databases and fake/local inputs. Do not change their fixture to point at `tradex.db`. See [Module Flow and Manual Testing Guide](../MODULE_FLOW_AND_MANUAL_TESTING.md) for all module test commands and the full safe paper-workflow sequence.
