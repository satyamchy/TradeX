"""Command line runner:  python -m modules.M2_tradingagents RELIANCE TCS --profile INTRADAY

Run it from the ``backend/`` folder. Progress goes to stderr, the JSON result to stdout.
Something broken?  python -m modules.M2_tradingagents doctor [--online]
Want to watch every agent work?  add --debug
WARNING: this makes real LLM and market-data calls (they cost money / API quota).
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from pathlib import Path

from . import get_service
from config.analysis_profiles import PROFILES
from schemas.m2_analysis_schema import BatchAnalysisRequest, StockInput


def _load_candidates(path: str) -> list[StockInput]:
    """Read Module 1's response JSON (``{"candidates": [...]}``) or a bare list."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    items = data["candidates"] if isinstance(data, dict) else data
    return [StockInput.model_validate(item) for item in items]


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "doctor":              # preflight check, no analysis is run
        from .doctor import run
        return run(online="--online" in argv[1:])
    parser = argparse.ArgumentParser(prog="python -m modules.M2_tradingagents", description=__doc__)
    parser.add_argument("symbols", nargs="*", help="stock names, e.g. RELIANCE TCS (or RELIANCE.NS)")
    parser.add_argument("--candidates-file", help="Module 1 response JSON file with a 'candidates' list")
    parser.add_argument("--exchange", default="NSE", help="NSE (default) or BSE, for plain symbols")
    parser.add_argument("--profile", default="INTRADAY", choices=sorted(PROFILES))
    parser.add_argument("--date", help="analysis date YYYY-MM-DD (default: today, IST)")
    parser.add_argument("--analysts", help="comma list overriding the profile: market,social,news,fundamentals")
    parser.add_argument("--dhan", action=argparse.BooleanOptionalAction, default=None,
                        help="--dhan / --no-dhan: read prices from Dhan / Yahoo (needs M2_DHAN_ENABLED=true and security_id)")
    parser.add_argument("--out", help="also write the JSON result to this file")
    parser.add_argument("--debug", action="store_true",
                        help="print every agent message while it runs, and full tracebacks (same as M2_DEBUG=true)")
    args = parser.parse_args(argv)
    if args.debug:
        os.environ["M2_DEBUG"] = "true"           # must be set before the service is created

    stocks: list[StockInput | str] = list(args.symbols)
    if args.candidates_file:
        stocks += _load_candidates(args.candidates_file)
    if not stocks:
        parser.error("give at least one symbol or --candidates-file")

    logging.basicConfig(level=logging.INFO, stream=sys.stderr, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)          # one INFO line per HTTP call is just noise
    if args.debug:
        logging.getLogger("m2_tradingagents").setLevel(logging.DEBUG)   # our own detail, not every library's
    batch = BatchAnalysisRequest(
        stocks=stocks, exchange=args.exchange, analysis_profile=args.profile,
        analysis_date=args.date, use_dhan=args.dhan,
        analysts=[a for a in args.analysts.split(",")] if args.analysts else None,
    )
    from modules.M6_activity.store import standalone_recording
    with standalone_recording():
        result = get_service().analyze_many(batch)
    output = result.model_dump_json(indent=2)
    if args.out:
        Path(args.out).write_text(output, encoding="utf-8")
    print(output)
    return 0 if result.status != "FAILED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
