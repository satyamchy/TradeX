"""Offline inventory only. No app imports, database, dotenv or network."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def audit(root):
    checks = [
        "backend/main.py",
        "backend/config/auth.py",
        "backend/config/scheduler.py",
        "backend/models/trading.py",
        "backend/migrations/desk.py",
        "frontend/src/main.tsx",
        "frontend/package-lock.json",
        "tests/backend/test_architecture.py",
        ".codex/DHAN_API.md",
        ".github/workflows/regression.yml",
    ]
    checks.extend(
        "backend/modules/" + name
        for name in [
            "M1_stock_selection",
            "M2_tradingagents",
            "M3_decision_engine",
            "M4_execution",
            "M5_position_monitoring",
            "M6_activity",
        ]
    )
    for path in checks:
        try:
            target = root / path
            valid = (
                any(target.glob("*.py"))
                if path.startswith("backend/modules/")
                else target.is_file() and target.stat().st_size > 0
            )
            yield ("verified" if valid else "warning"), path
        except OSError:
            yield "could_not_run", path
    yield "unknown", "Production session policy, database locks and live authorization"
    yield "could_not_run", "Broker and deployment probes excluded by offline policy"


if __name__ == "__main__":
    results = list(audit(ROOT))
    for state, detail in results:
        print(state, detail)
    raise SystemExit(int(any(state != "verified" for state, _ in results[:-2])))
