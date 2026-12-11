# Paper-only manual verification

Run from backend in PowerShell. Use a disposable database and trader account. Set the mode before launching the API.

```powershell
$env:TRADING_MODE='paper'
$env:LIVE_TRADING_ENABLED='false'
$env:LEGACY_PAPER_AUTOMATION='false'
$env:DATABASE_PATH='data/manual-verification.db'
.\.venv\Scripts\python.exe -m uvicorn app.application:app
```

Open http://127.0.0.1:8000/docs. Configure ADMIN_PASSWORD locally before first startup, sign in via POST /api/v1/auth/login, create a trader via POST /api/v1/users and sign in as the trader. The browser keeps the session cookie. Provide credentials only through the local configuration. Use the following methods and paths under /api/v1.

| Step | Request/input | Expected output and records | M6 evidence and failure check |
|---|---|---|---|
| M1 | POST /stock-selection/candidates using the OpenAPI request example with NSE, MANUAL and symbols RELIANCE, RELIANCE | Candidate batch with a duplicate rejection; inspect candidate_batches and stock_candidates | selected and rejected. Try an unknown symbol and unsupported exchange. |
| M2 | POST /paper/workflows with body from modules/M2_tradingagents/analysis/manual_seed.json and Idempotency-Key: investor-demo-1 | 202 with analysis_id. GET /paper/workflows/{analysis_id} until terminal. Inspect analysis_jobs and analysis_runs. This request makes a fresh manual candidate. | queued, analysis_attempt, recommendation; inspect /activity/usage. Repeat identical request/key, then try a changed symbol with that key. |
| M3 | POST /paper/workflows/{analysis_id}/advance after completion | Inspect decision.status, reason_codes and any approved intent in trade_decisions and approved_order_intents | entry_decision and, when sized, position_sizing. HOLD or REJECTED is legitimate. Try stale inputs via the existing module fixtures. |
| M4 | The same advance executes an approved paper entry. GET /paper/orders then POST /paper/orders/{order_id}/reconcile | Compare requested/filled/remaining quantities and execution_order_events. Record order UUID and repeat advance. | broker_submit, execute and reconcile. Verify only one economic entry. Simulate timeout with the existing gateway fixture only. |
| M5 | GET /paper/positions then POST /paper/positions/RELIANCE/reassess | HOLD, DATA_UNAVAILABLE or EXIT_CANDIDATE. An approved exit produces a paper sell. Inspect position_monitor_triggers and confirmed sell fills. | monitor, exit_handoff and closed when applicable. Repeat reassessment and inspect trigger and order identities. |
| M6 | GET /activity/timeline/{analysis_id}, repeat with ?view=records; GET /activity/errors, /activity/durations, /activity/usage and /activity/performance?mode=PAPER | Match decision, intent and order IDs to source records; check realized P&L only for confirmed exits | Sign in as a different trader and verify isolation. Compare partial exits manually. |

Inspect backend/logs and the API console for request and analysis IDs. The activity database is adjacent to DATABASE_PATH with suffix .activity.sqlite3. A seed does not guarantee a BUY or a subsequent market trigger. A reproducible winning or losing example requires controlled market and provider inputs.

## Independent commands

Run `.\.venv\Scripts\python.exe -m modules.M2_tradingagents RELIANCE --profile INTRADAY` for standalone research only. This uses real provider quota when configured. For deterministic module checks, run the existing tests separately with `python -m pytest modules/M1_stock_selection/tests -q`, substituting `M2_tradingagents/analysis`, `M3_decision_engine`, `M4_execution` or `M5_position_monitoring` for the module path. M3-M5 have service entry points and fixtures rather than standalone trading executables. Historical-migration fixtures currently need the missing Alembic directory. M6 can be inspected independently through its read endpoints after application startup.

For M1 output to feed M2 directly, POST /analysis/jobs with the returned candidate_id, the supported provider and a registered profile from the OpenAPI schema and profile registry. Poll GET /analysis/jobs/{analysis_id} and GET /analysis/results/{analysis_id}. The paper workflow shortcut above owns its own seed. See the [contract and breakpoint guide](../modules/MODULE_FLOW_AND_MANUAL_TESTING.md).
