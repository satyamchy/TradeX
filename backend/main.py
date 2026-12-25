"""One stock through Module 2. Prints the AnalysisResponse JSON for Module 3.

Run from the backend folder with the project virtualenv (not global Python):

    .venv\\Scripts\\activate
    python main.py RELIANCE
    python main.py RELIANCE --profile INTRADAY

Preflight:  python -m modules.M2_tradingagents doctor

This file does not build the TradingAgents graph. analyze_stock does that.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

if __name__ != "__main__":
    from app.desk.main import app as app


def _check_runtime() -> None:
    """Fail fast when global Python has a broken LangGraph install."""
    try:
        from langgraph.prebuilt import InjectedState  # noqa: F401
    except ImportError as exc:
        backend = Path(__file__).resolve().parent
        venv_py = backend / ".venv" / "Scripts" / "python.exe"
        in_venv = sys.prefix != sys.base_prefix
        print(f"ERROR: {exc}", file=sys.stderr)
        print(f"       Python: {sys.executable}", file=sys.stderr)
        if not in_venv:
            print(
                "       You are not using backend/.venv. Global site-packages often break "
                'langgraph.prebuilt ("unknown location").',
                file=sys.stderr,
            )
        if venv_py.is_file():
            print(f"       Try:  {venv_py} main.py RELIANCE", file=sys.stderr)
        print(
            "       Or:  .venv\\Scripts\\activate  then  pip install -r requirements.txt",
            file=sys.stderr,
        )
        print("       Then:  python -m modules.M2_tradingagents doctor", file=sys.stderr)
        raise SystemExit(2) from exc


def main(argv: list[str] | None = None) -> int:
    from modules.M2_tradingagents import analyze_stock
    from modules.M2_tradingagents.profiles import PROFILES
    parser = argparse.ArgumentParser(prog="python main.py", description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("symbol", nargs="?", help="one stock, e.g. RELIANCE")
    source.add_argument("--seed", type=Path, help="path to a JSON stock candidate")
    parser.add_argument("--profile", choices=sorted(PROFILES))
    parser.add_argument("--exchange", default="NSE", help="NSE (default) or BSE")
    args = parser.parse_args(argv)
    if args.seed:
        from modules.M2_tradingagents.analysis.manual_seed import ManualStockSeed

        try:
            seed = ManualStockSeed.model_validate_json(args.seed.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as exc:
            parser.error(str(exc))
        stock = seed.model_dump()
    else:
        stock = {"symbol": args.symbol, "exchange": args.exchange}
    _check_runtime()
    result = analyze_stock(**stock, analysis_profile=args.profile or ("INTRADAY_LIGHT" if args.seed else "INTRADAY"))
    print(result.model_dump_json(indent=2))
    return 0 if result.status != "FAILED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
