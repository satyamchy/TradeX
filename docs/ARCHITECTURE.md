# Architecture navigation

Follow the [map](../REPO_MAP.md) from React to FastAPI. A desk action passes through HTTP validation and the controller to the responsible service. Scheduled jobs call services directly. Signed sessions identify the account. Authorization and user-scoped queries protect data. The desk scheduler uses single-worker ownership during deployment overlap.

See [boundaries](../.codex/ARCHITECTURE.md), [schema](../.codex/DATABASE.md), [execution](../.codex/TRADING_FLOW.md) and [broker reference](../.codex/DHAN_API.md). Engineering scripts run outside the app and never import its runtime.
