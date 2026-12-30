# Verified decisions

- 2026-12-31 — [Paper autopilot](../backend/modules/M3_decision_engine/session/autopilot.py) reuses the leased desk worker and the Command Center ledger. It runs independently of the browser, checks completed NSE candles and preserves approvals. Manual sessions stay manual. See [offline coverage](../tests/backend/test_autopilot.py).

- 2026-12-30 — [Development workflows](DEVELOPMENT.md) keep small fixes and standalone tests developer-controlled. Features and major architecture changes use a reviewed spec and independent verification. [Shared instructions](../AGENTS.md) retain risk approval in both workflows.

- One public desk root keeps middleware and lifespan composition together. Evidence in [main.py](../backend/main.py).
- M2 supplies evidence, M3 owns authorization and M4 owns Dhan communication. See [ownership](../.codex/MODULES.md).
- Windows regression remains the application gate. See [regression.yml](../.github/workflows/regression.yml). Additional tooling runs separately in [engineering.yml](../.github/workflows/engineering.yml).

When an approved decision lands, append its date, scope, rationale, consequences and link to implementation or merged PR. Mark superseded entries and update [the map](../REPO_MAP.md). Keep proposals in issues.
