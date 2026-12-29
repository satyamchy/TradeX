# Verified decisions

- One public desk root keeps middleware and lifespan composition together. Evidence in [main.py](../backend/main.py).
- M2 supplies evidence, M3 owns authorization and M4 owns Dhan communication. See [ownership](../.codex/MODULES.md).
- Windows regression remains the application gate. See [regression.yml](../.github/workflows/regression.yml). Additional tooling runs separately in [engineering.yml](../.github/workflows/engineering.yml).

When an approved decision lands, append its date, scope, rationale, consequences and link to implementation or merged PR. Mark superseded entries and update [the map](../REPO_MAP.md). Keep proposals in issues.
