# Module 2 - what every file does

Keep this file in step with the code: `tests/test_module_files_doc.py` fails if a `.py` file
exists that is not described here.

## How a request flows

```
caller (Module 1 / manual / API / CLI)
   -> analysis/analysis.py -> analyze_stock / analyze_stocks
   -> schemas.AnalysisRequest                     validates symbol, profile, date
   -> service.TradingAgentsService.analyze
        - dhan_data  : decides + prepares optional Dhan prices
        - knowledge  : loads the operator knowledge text
        - graph.py   : builds the TradingAgents graph (+ knowledge)
        - vendor/tradingagents : the agent team runs (LangGraph + LangChain LLMs)
        - extract    : agent state -> research JSON + BUY/HOLD/SELL
   -> schemas.AnalysisResponse  -> saved to data/.../results/*.json -> Module 3
```

## Code files (`backend/modules/M2_tradingagents/`)

| File | What it is for | Main things inside | Used by |
|---|---|---|---|
| `analysis/analysis.py` | Validate requests and reuse the configured service. | `analyze_stock()`, `analyze_stocks()`, `get_service()` | Public package and CLI |
| `__init__.py` | Public entry points. Puts `vendor/` on `sys.path` so the upstream code imports unchanged. Loads no LLM library. | `analyze_stock()`, `analyze_stocks()`, `get_service()` | other modules, `__main__.py` |
| `__main__.py` | Command line runner: `python -m modules.M2_tradingagents RELIANCE TCS`. | `main()`, `--candidates-file` (Module 1 JSON), `--dhan/--no-dhan` | you, scripts |
| `backend/config/analysis_settings.py` | The one place for configuration, read from env / `.env`: LLM provider+models, retries, Dhan switches, knowledge file. Holds no secrets. | `M2Settings`, `M2Settings.from_env()` | `service.py` |
| `usage.py` | Counts provider-reported tokens for each analysis | `reported_usage()` | research providers |
| `backend/config/analysis_profiles.py` | Presets: which analysts run and how many debate rounds (INTRADAY / SWING / RESEARCH). Edit to trade cost for depth. | `PROFILES`, `get_profile()` | `backend/schemas/analysis_schema.py`, `service.py` |
| `backend/utils/tickers.py` | `RELIANCE` + `NSE` -> `RELIANCE.NS`; symbol validation; helpers for base symbol/exchange. | `to_yahoo_ticker()`, `base_symbol()`, `exchange_of()`, `is_indian()` | `backend/schemas/analysis_schema.py`, `service.py` |
| `backend/schemas/analysis_schema.py` | The JSON contracts: what goes in and what Module 3 receives. | `AnalysisRequest`, `BatchAnalysisRequest`, `AnalysisResponse`, `Research`, `KnowledgeInfo`, `StockInput` | everything |
| `service.py` | The orchestrator. Runs one or many analyses, retries transient errors, applies Dhan/knowledge, saves results. | `TradingAgentsService.analyze / analyze_many / get_result`, `_build_config`, `_plan_dhan` | `__init__.py`, `backend/routes/route_m2.py` |
| `graph.py` | The TradingAgents graph plus ONE extension: operator knowledge is appended to the context every agent reads. Subclasses upstream, edits nothing. | `create_graph()`, `M2Graph.resolve_instrument_context` | `service.py` |
| `extract.py` | Turns the agents' final state into the research JSON and maps the 5-tier rating to BUY/HOLD/SELL/REVIEW. | `build_research()`, `map_rating()` | `service.py` |
| `errors.py` | Decides if a failure is worth retrying (rate limit, timeout, 5xx) and removes secrets (API keys, JWTs) from any text shown. | `is_transient()`, `redact()`, `describe()` | `service.py`, `dhan_data.py` |
| `knowledge.py` | Extra context for the LLMs. Reads a text file now; a database provider can replace it later (same `get(agent_id)` method). | `FileKnowledgeProvider`, `KnowledgeDoc`, `render_block()`, `AGENT_ID` | `service.py` |
| `dhan_data.py` | OPTIONAL Dhan daily candles instead of Yahoo for the run's own stock; fallback to Yahoo; per-run failure counting. | `DhanHistoricalClient`, `DhanPlan`, `install()`, `get_daily_frame()`, `begin_run/end_run` | `service.py` |
| `doctor.py` | Preflight check (`python -m modules.M2_tradingagents doctor [--online]`): finds broken packages, missing API keys, a model without tool calling, Yahoo problems. Prints PASS/WARN/FAIL with the fix. | `run()` | `__main__.py` |
| `backend/routes/route_m2.py` | Optional FastAPI routes `/m2/...`. Has the hook for your role check (`can_use_dhan`). | `create_router()` | main app |

## Other files

| File | Purpose |
|---|---|
| `README.md` | How to install, configure and use the module; JSON examples; limits. |
| `MODULE_FILES.md` | This file. |
| `knowledge.example.txt` | A sample for the knowledge file. Not active: copy it to `data/M2_tradingagents/knowledge/knowledge.txt`. |
| `vendor/tradingagents/` | The upstream TradingAgents source, unmodified. Do not edit. |
| `vendor/UPSTREAM.md` | Where the vendored code came from, how to upgrade, licence note. |
| `../../requirements.txt` | Every package the module needs (the single place). |
| `../../.env.example` | Settings and API keys template. |

## Tests (`tests/`, no network, no cost)

| File | What it checks |
|---|---|
| `conftest.py` | Shared fixtures and `FakeGraph` (a scripted stand-in for the agent graph). |
| `dhan_fakes.py` | A fake Dhan HTTP layer shared by the Dhan tests. |
| `test_tickers_and_extract.py` | Symbol rules, rating mapping, research extraction, error classification, secret removal. |
| `test_service.py` | Output contract, persistence, config mapping, retries, failures, batch behaviour. |
| `test_dhan.py` | Dhan client, error mapping, routing into upstream, gating by env/role, fallback, fail-closed. |
| `test_knowledge.py` | Knowledge file rules (missing, blank, BOM, truncation), version hash, service wiring, DB plug-in. |
| `test_real_graph_offline.py` | The REAL agent graph with a scripted fake LLM: INTRADAY and SWING end to end. |
| `test_real_graph_extras.py` | Real graph: knowledge reaches every agent prompt; Dhan candles feed stock data + indicators; Dhan outage fallback. |
| `test_router.py` | The FastAPI routes. |
| `test_module_files_doc.py` | Fails if a file in this module is missing from this document. |

- `data_observer.py` records provider usage by wrapping data adapters once.
