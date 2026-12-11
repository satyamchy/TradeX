# TradeX cleanup audit
Review scope includes application imports, FastAPI composition, environment gates, the storage bootstrap and dynamically registered research providers. A lack of static references is insufficient evidence for deletion. No files were deleted.

| Path | Current purpose | Why consider cleanup | Dependencies | Action | Deletion risk |
|---|---|---|---|---|---|
| **/__pycache__/, .pytest_cache/ | Interpreter and runner caches | Regenerated locally | Python, pytest | SAFE TO DELETE while idle | Low |
| .venv/ | Installed runtime | Large, machine-specific | API, TradingAgents, operator CLI | KEEP until installation can be reproduced | High |
| logs/, data/ | Diagnostics, research results, caches and runtime inputs | Mixed retention needs | Operators, provider configuration, historical results | REVIEW BEFORE DELETION per artifact | High |
| api/, app/broker/, app/workflows/ | Compatibility imports | Duplicate names obscure canonical module owners | Legacy imports and external consumers | REVIEW BEFORE DELETION | Medium |
| app/harness/, app/trading/, app/api/automation.py | Optional scheduler and shared market services | Two operating modes to maintain | LEGACY_PAPER_AUTOMATION, screener, dynamic route imports | REFACTOR after caller inventory | High |
| swagger/m2_app.py | Independent M2 API entry | Secondary startup surface | Manual research integrations | REVIEW BEFORE DELETION | Medium |
| docs/M2_*.md, modules/M2_tradingagents/*.md | Research guides | Overlapping subjects | Operator onboarding | REFACTOR into canonical links | Low |
| modules/*/tests/ | Regression and failure checks | No evidence these checks are redundant | Module contracts and fixtures | KEEP | High |
| modules/M2_tradingagents/vendor/ | Bundled upstream graph and dynamically selected tools | Large optional provider surface | Graph factories, registry and lazy imports | KEEP | High |
| requirements*.txt | API and research dependency sets | Some packages are optional by profile | Dhan SDK, LangChain and provider extras | KEEP pending clean-environment dependency tracing | High |
| modules/pipeline/account_schema.sql, app/shared/migrations.py | Fresh and historical storage initialization | Different initialization paths | Production data and dynamic model registration | KEEP | Critical |

No individual production function, dependency or debug script was established as dead. Retain legacy entry points until import consumers, deployment commands and existing database upgrade paths have been exercised.
