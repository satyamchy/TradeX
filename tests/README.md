# TradeX regression

All project-owned regression files live here. Edit backend tests in `tests/backend/`, component tests in `tests/frontend/src/` and Playwright scenarios in `tests/frontend/browser/`. The runner recreates package-relative paths in disposable working copies. Map traceback paths back to these source folders when debugging. The optional legacy Chrome script can be run from `backend/` with `python ../tests/backend/check_workspace_ui.py`.

Use Python 3.11, Node 24 and Chrome on Windows. From the project root, create backend\.venv if missing, then install the tools once.

```powershell
backend\.venv\Scripts\python -m pip install -r tests/backend/requirements-test.txt
npm.cmd ci --prefix frontend
.\run-tests.cmd
```

Each invocation prints a new tests/reports/<run>/index.html path. A failed command including a static analysis finding returns a nonzero exit. CI uses Playwright Chromium and runs the full command on pushes, pull requests and at 02:00 IST nightly.

| Argument | Scope |
| --- | --- |
| backend | Dashboard and module pytest tests plus the built SPA root check |
| api | Dashboard integration, contract and supporting unit tests |
| frontend | Vitest with V8 coverage |
| e2e | Vite build, temporary Uvicorn server on loopback port 18764 and Playwright |
| quality | Ruff F rules, Vulture at 90%, ESLint unused variables and debugger, Knip |

Set $env:TRADEX_MAX_MS='5000' to change the per-request TestClient ceiling. It includes local processing and any followed redirects. Endpoint counts reflect the authenticated desk app's OpenAPI methods plus the scanner redirect and events socket. Add newly hidden routes or sockets to tests/backend/test_contract.py. A status code records observation only. Review the assertions and exercise authenticated success cases for new operations. Coverage excludes Python vendor and test code. Frontend coverage comes from Vitest only. Treat reports and traces as private.

Python runs on a temporary copy without project environment files, databases or runtime data. Child processes receive a restricted environment. Python socket connections are limited to loopback. Native networking libraries can bypass Python socket instrumentation. Keep provider fixtures offline and never configure actual credentials. The existing M2 fake graph, broker mocks and synthetic DEMO market are the primary test doubles. No tests should target the developer's running desk.

## Regression coverage and setup

The browser suite checks desktop and mobile navigation, POST logout, scanner filter reset, the controls response, watchlist and schedule availability, and the DEMO journey. It does not exercise every possible combination of forms, credentials or broker entitlements. Component tests cover scanner pagination and a slow status request. API tests check control types, scanner defaults, snapshot contents, sanitized broker failures and other route contracts.

M3 and M4 tests create fresh SQLite databases with the modular initializer. Independent risk cases use separate databases because an analysis and strategy version identify a persisted decision. Replaying the same decision still has its own test. Historical SQLite upgrades need the original Alembic scripts. Never stamp a legacy database as current to bypass a missing revision.

## Cleanup audit

Ruff checks imports and redefinitions. ASGI and controller exports are explicit, and model registration imports retain targeted annotations. Vulture annotations identify framework callback and header parameters. Knip runs on a temporary source copy with packages in the parent frontend directory. Its local config accounts for Vite and tsc provided by that parent and for coverage and ESLint invoked directly by the Python runner. The frontend build separately exercises tsc and Vite via npm run build.

### Original review before cleanup

The following historical findings document why some imports and callbacks must remain. Use the latest quality report for open findings.

| Exact path | Reason and references | Risk and action |
| --- | --- | --- |
| frontend/src/Paper.tsx | Knip flags Summary. Paper renders this function internally. No external import found. | Low. Consider removing only the export. |
| tests/frontend/src/Workspace.test.tsx | ESLint flags the unused options argument in the fetch stub at line 55. The stub's signature types recorded calls. | Low. Check TypeScript inference before renaming the parameter. |
| frontend/package.json | Knip flags @vitest/coverage-v8. Vitest loads it dynamically when regression.py passes --coverage. | High. Keep it. |
| tests/backend/check_workspace_ui.py | Standalone browser script overlaps navigation.spec.ts and starts app.desk.main. It also checks restart and automation behavior. | Medium. Retain until those assertions have equivalents. |
| backend/app/application.py | Legacy create_app builds a second FastAPI application. The public app alias imports the desk. Architecture documentation references this module. | High. Inventory external ASGI consumers and legacy configuration before deprecating the factory. Keep the alias. |
| backend/main.py | Ruff flags the app alias. ASGI import strings resolve it at runtime. The CLI also runs M2. | High. Preserve both entry points. |
| backend/modules/pipeline/storage.py | Six seemingly unused model imports register SQLAlchemy metadata before create_all. Historical databases use separate initialization. | High. Keep imports and investigate missing Alembic scripts separately. |
| backend/app/desk/router.py | Vulture flags x_tradex on paper. FastAPI consumes the Header annotation at registration. | High. Retain request validation. |
| backend/modules/M5_position_monitoring/agents/position_guardian/routes.py | Same header pattern on Guardian mutations. | High. Retain validation. |
| backend/modules/M6_activity/model_usage.py | Vulture flags prompts and input_str in runtime callback signatures. | Medium. Verify upstream callback keyword compatibility before any edit. |
| tests/backend/modules/M2_tradingagents/tests/test_real_graph_offline.py | run_manager is unused in the fake graph callback. | Medium. Keep the framework signature. |

The desk lifespan creates discovery, Guardian, monitoring and broker refresh tasks dynamically. Static call counts cannot establish that these jobs are unused. No directory was established safe for removal. Runtime data, migration assets and vendor code are outside the cleanup scope.


### Original Ruff findings

Paths below are relative to the repository. Line numbers refer to the inspected version. Each row groups findings with the same dependencies and action.

| Path | Evidence and consumers | Risk and proposed action |
| --- | --- | --- |
| backend/app/desk/router.py | Line 6 imports backtest and evaluate from strategy. The endpoints delegate to M6 workspace research. No direct consumers of these aliases found. | Low. Drop only these two imports after approval and retest signals and backtest. |
| backend/app/desk/scanner/storage.py | uuid4 at line 7 has no local call. Scanner storage reads existing scan IDs. | Low. Drop import after checking scanner history. |
| backend/app/shared/providers.py | Lines 4-7 re-export M3 and M5 interfaces. The module explicitly declares compatibility as its purpose. | High. Preserve until external clients migrate. |
| backend/app/trading/suggestions.py | Line 81 uses an f-string without substitution. pending.py imports build_suggestion. | Low. Remove only the f prefix after comparing output. |
| backend/config/init_db.py | models.trading populates ORM metadata during startup. | High. Keep side-effect import and test fresh schemas. |
| backend/controller/workspace_controller.py | timeline and outcomes are re-exported from M6. routes/workspace_routes.py calls both through the controller module. | High. Retain. |
| backend/modules/M2_tradingagents/analysis/providers.py | Line 86 imports the package immediately before the lazy tradingagents imports to register bundled sources. | High. Preserve initialization order. |
| backend/modules/M2_tradingagents/dhan_data.py | datetime and timedelta at line 31 have no local reads. Dhan adapter tests exercise the module. | Low. Review removal of those imports only. |
| backend/modules/M2_tradingagents/service.py | Research imported from schemas at line 44 has no local read or direct downstream import found. | Medium. Check external service API users first. |
| tests/backend/modules/M2_tradingagents/tests/test_real_graph_extras.py | Three test arguments shadow offline imported from test_real_graph_offline. Pytest looks up the fixture by name. | High. Keep fixture registration. |
| backend/modules/M5_position_monitoring/agents/position_guardian/agent.py | json import at line 2 has no local reference. HTTPX handles JSON responses. | Low. Review removing only the import and run invalid AI tests. |
| backend/modules/M5_position_monitoring/agents/position_guardian/service.py | datetime at line 3 has no local read. Guardian monitoring calls the service. | Low. Review the import and rerun expiry tests. |
| backend/routes/trading_routes.py | Imported snapshot is called by app/desk/main.py on both HTTP and socket paths. | High. Keep re-export. |
| tests/backend/test_desk.py | step and PaperBroker imports at lines 76-77 have no reads. fixture_wallet constructs the wallet. | Low. Review removing those imports only. |
| tests/backend/test_guardian.py | PaperBroker at line 14 has no direct use. Tests obtain wallets through helpers. | Low. Review removing only the import. |
| tests/backend/test_scanner.py | date at line 2 is unused. Scanner tests use datetime fixtures. | Low. Review removing only date. |
