"""Analysis profiles: which analysts run and how long the agents debate.

Edit this file to tune cost/speed. More analysts and more debate rounds = more LLM
calls = slower and more expensive.

NOTE: TradingAgents reads DAILY candles (Yahoo ``history``), not intraday bars. The
"INTRADAY" profile is therefore the fast / short-horizon preset, not a tick-level
signal. Entry, stop-loss and target must still come from live prices in Module 3.
"""

from __future__ import annotations

from dataclasses import dataclass

ALL_ANALYSTS = ("market", "social", "news", "fundamentals")  # what TradingAgents v0.7.1 supports


@dataclass(frozen=True)
class Profile:
    name: str
    analysts: tuple[str, ...]
    debate_rounds: int      # bull vs bear rounds
    risk_rounds: int        # aggressive / conservative / neutral risk rounds
    max_tool_rounds: int    # LLM↔tool loops per analyst before it must write its report
    description: str


PROFILES: dict[str, Profile] = {
    p.name: p
    for p in (
        Profile("INTRADAY_LIGHT", ("market",), 1, 1, 2,
                "Market analyst only, with up to two tool rounds for the analyst."),
        Profile("INTRADAY", ("market", "social", "news"), 1, 1, 3,
                "Fast: technical + sentiment + news. Skips slow-moving fundamentals."),
        Profile("SWING", ALL_ANALYSTS, 1, 1, 6,
                "All four analysts, one debate round."),
        Profile("RESEARCH", ALL_ANALYSTS, 2, 2, 12,
                "Deepest: all analysts, two debate rounds. Slowest and most expensive."),
    )
}


def get_profile(name: str) -> Profile:
    try:
        return PROFILES[name.strip().upper()]
    except (KeyError, AttributeError):
        raise ValueError(f"Unknown analysis_profile {name!r}; choose one of {sorted(PROFILES)}") from None
