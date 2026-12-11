"""Module 2 settings: the ONE place where LLM provider, models, data source and paths are chosen.

Everything is read from environment variables (or a ``.env`` file in the working
directory), so switching provider or data source never touches code.

A value left unset means "use the TradingAgents default" for that option.
Secrets (``DHAN_ACCESS_TOKEN``, ``DHAN_CLIENT_ID``, LLM API keys) are NOT stored here:
they are read from the environment at the moment they are needed.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from dotenv import find_dotenv, load_dotenv

_TRUE = {"1", "true", "yes", "on"}
_FALSE = {"0", "false", "no", "off"}

DEFAULT_DHAN_BASE_URL = "https://api.dhan.co/v2"


def default_data_dir() -> Path:
    """backend/data/M2_tradingagents  (this file lives in backend/modules/M2_tradingagents/)."""
    return Path(__file__).resolve().parents[2] / "data" / "M2_tradingagents"


def _opt(env: Mapping[str, str], key: str) -> str | None:
    value = env.get(key)
    if value is None:
        return None
    value = value.strip()
    return value or None


def _bool(env: Mapping[str, str], key: str, default: bool) -> bool:
    value = _opt(env, key)
    if value is None:
        return default
    value = value.lower()
    if value in _TRUE:
        return True
    if value in _FALSE:
        return False
    raise ValueError(f"{key} must be a boolean (true/false), got {value!r}")


def _number(env: Mapping[str, str], key: str, default, cast, minimum):
    value = _opt(env, key)
    if value is None:
        return default
    try:
        parsed = cast(value)
    except ValueError as exc:
        raise ValueError(f"{key} must be a number, got {value!r}") from exc
    if parsed < minimum:
        raise ValueError(f"{key} must be >= {minimum}, got {parsed}")
    return parsed


@dataclass(frozen=True)
class M2Settings:
    # --- LLM (any LangChain-backed provider TradingAgents supports) -------------
    llm_provider: str | None = None      # openai | google | anthropic | groq | deepseek | ollama | ...
    quick_model: str | None = None       # analysts, researchers, debaters, trader
    deep_model: str | None = None        # research manager + portfolio manager
    quick_provider: str | None = None    # optional: run the quick tier on a different provider
    deep_provider: str | None = None     # optional: run the deep tier on a different provider
    backend_url: str | None = None       # optional custom/OpenAI-compatible endpoint
    # --- behaviour ---------------------------------------------------------------
    data_dir: Path = None                # results, reports, cache, TradingAgents memory log
    save_reports: bool = True            # also write the HTML/markdown report per analysis
    max_retries: int = 2                 # retries for transient LLM/network errors
    retry_backoff_seconds: float = 5.0   # doubles on every retry
    max_parallel: int = 1                # stocks analysed at the same time in a batch
    debug: bool = False                  # True = print every agent message while it runs + full tracebacks
    fallback_provider: str | None = None   # optional 2nd LLM used if the primary fails (rate limit, outage, bad key)
    fallback_quick_model: str | None = None
    fallback_deep_model: str | None = None
    llm_max_retries: int = 6             # retries PER LLM CALL (honours the provider's Retry-After), instead of restarting the whole run
    # --- optional Dhan historical prices (Yahoo Finance is used unless these allow Dhan) -------
    dhan_enabled: bool = False           # MASTER SWITCH. False = Dhan is never called, whatever a request says
    dhan_use_by_default: bool = False    # True = every analysis uses Dhan unless the request says use_dhan=false
    dhan_fallback_to_yahoo: bool = True  # Dhan failed -> let Yahoo answer (False = fail closed, rating REVIEW)
    dhan_base_url: str = DEFAULT_DHAN_BASE_URL
    dhan_timeout_seconds: float = 15.0
    # --- optional external knowledge given to every agent -------------------------------------
    knowledge_enabled: bool = True       # a missing default file simply means "no knowledge"
    knowledge_file: Path | None = None   # set = this exact file, and it MUST exist; None = default location
    knowledge_max_chars: int = 6000      # it is sent with EVERY agent call, so keep it short

    def __post_init__(self):
        if self.data_dir is None:
            object.__setattr__(self, "data_dir", default_data_dir())
        object.__setattr__(self, "data_dir", Path(self.data_dir).expanduser().resolve())
        if self.knowledge_file is not None:
            object.__setattr__(self, "knowledge_file", Path(self.knowledge_file).expanduser())
        if not self.dhan_base_url.lower().startswith("https://"):
            raise ValueError("M2_DHAN_BASE_URL must start with https:// (the access token is sent to it)")

    @property
    def fallback_configured(self) -> bool:
        """A fallback LLM is used only when its provider AND both models are set."""
        return bool(self.fallback_provider and self.fallback_quick_model and self.fallback_deep_model)

    @property
    def knowledge_path(self) -> Path:
        """The file knowledge is read from: the configured one, else <data_dir>/knowledge/knowledge.txt."""
        return self.knowledge_file or self.data_dir / "knowledge" / "knowledge.txt"

    @property
    def knowledge_file_is_explicit(self) -> bool:
        """True when the operator named the file: then a missing file is an error worth a warning."""
        return self.knowledge_file is not None

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "M2Settings":
        if env is None:
            load_dotenv(find_dotenv(usecwd=True))
            env = os.environ
        data_dir = _opt(env, "M2_DATA_DIR")
        knowledge_file = _opt(env, "M2_KNOWLEDGE_FILE")
        return cls(
            llm_provider=_opt(env, "M2_LLM_PROVIDER"),
            quick_model=_opt(env, "M2_QUICK_MODEL"),
            deep_model=_opt(env, "M2_DEEP_MODEL"),
            quick_provider=_opt(env, "M2_QUICK_PROVIDER"),
            deep_provider=_opt(env, "M2_DEEP_PROVIDER"),
            backend_url=_opt(env, "M2_BACKEND_URL"),
            data_dir=Path(data_dir) if data_dir else None,
            save_reports=_bool(env, "M2_SAVE_REPORTS", True),
            max_retries=_number(env, "M2_MAX_RETRIES", 2, int, 0),
            retry_backoff_seconds=_number(env, "M2_RETRY_BACKOFF_SECONDS", 5.0, float, 0.0),
            max_parallel=_number(env, "M2_MAX_PARALLEL", 1, int, 1),
            debug=_bool(env, "M2_DEBUG", False),
            llm_max_retries=_number(env, "M2_LLM_MAX_RETRIES", 6, int, 0),
            fallback_provider=_opt(env, "M2_FALLBACK_PROVIDER"),
            fallback_quick_model=_opt(env, "M2_FALLBACK_QUICK_MODEL"),
            fallback_deep_model=_opt(env, "M2_FALLBACK_DEEP_MODEL"),
            dhan_enabled=_bool(env, "M2_DHAN_ENABLED", False),
            dhan_use_by_default=_bool(env, "M2_DHAN_USE_BY_DEFAULT", False),
            dhan_fallback_to_yahoo=_bool(env, "M2_DHAN_FALLBACK_TO_YAHOO", True),
            dhan_base_url=_opt(env, "M2_DHAN_BASE_URL") or DEFAULT_DHAN_BASE_URL,
            dhan_timeout_seconds=_number(env, "M2_DHAN_TIMEOUT_SECONDS", 15.0, float, 1.0),
            knowledge_enabled=_bool(env, "M2_KNOWLEDGE_ENABLED", True),
            knowledge_file=Path(knowledge_file) if knowledge_file else None,
            knowledge_max_chars=_number(env, "M2_KNOWLEDGE_MAX_CHARS", 6000, int, 200),
        )
