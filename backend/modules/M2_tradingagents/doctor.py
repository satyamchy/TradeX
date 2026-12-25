"""Preflight check: finds WHY a run would fail, before spending any money.

    python -m modules.M2_tradingagents doctor            # offline: Python, packages, imports, settings
    python -m modules.M2_tradingagents doctor --online   # + Yahoo data, LLM answer, LLM tool-calling (2 tiny LLM calls)

Prints [PASS] / [WARN] / [FAIL] / [INFO] lines with a fix for every FAIL. Never prints secret values.
"""

from __future__ import annotations

import importlib
import importlib.metadata as md
import importlib.util
import os
import sys
import tempfile
import traceback
from pathlib import Path

from .errors import describe

_PACKAGES = [
    "langgraph", "langgraph-prebuilt", "langgraph-checkpoint", "langgraph-checkpoint-sqlite",
    "langchain-core", "langchain-openai", "langchain-anthropic", "langchain-google-genai",
    "yfinance", "stockstats", "pandas", "pydantic", "python-dotenv", "requests",
]
# Which environment variable holds the API key for each provider TradingAgents supports.
_KEY_FOR_PROVIDER = {
    "openai": "OPENAI_API_KEY", "google": "GOOGLE_API_KEY", "anthropic": "ANTHROPIC_API_KEY",
    "groq": "GROQ_API_KEY", "deepseek": "DEEPSEEK_API_KEY", "openrouter": "OPENROUTER_API_KEY",
    "xai": "XAI_API_KEY", "mistral": "MISTRAL_API_KEY", "nvidia": "NVIDIA_API_KEY",
}
_FIX_PACKAGES = (
    "    python -m venv .venv\n"
    "    .venv\\Scripts\\activate          (Linux/Mac: source .venv/bin/activate)\n"
    "    pip install -r requirements.txt"
)


class _Report:
    def __init__(self):
        self.failures = 0

    def line(self, tag: str, message: str, fix: str | None = None):
        print(f"[{tag}] {message}")
        if fix:
            for row in fix.splitlines():
                print(f"       {row}")
        if tag == "FAIL":
            self.failures += 1

    def passed(self, message): self.line("PASS", message)
    def warn(self, message, fix=None): self.line("WARN", message, fix)
    def fail(self, message, fix=None): self.line("FAIL", message, fix)
    def info(self, message): self.line("INFO", message)


def _dist_dir(name: str) -> str | None:
    try:
        return str(Path(md.distribution(name).locate_file("")).resolve())
    except md.PackageNotFoundError:
        return None


def check_python(r: _Report):
    r.info(f"python {sys.version.split()[0]} at {sys.executable}")
    if sys.version_info < (3, 11):
        r.fail("Python 3.11 or newer is required", "install Python 3.11+ and recreate the virtual environment")
    in_venv = sys.prefix != sys.base_prefix
    if in_venv:
        r.passed("running inside a virtual environment")
    else:
        r.warn("NOT inside a virtual environment: packages from the global and the per-user (AppData\\Roaming) "
               "folders can mix, which is the usual cause of \"cannot import name ... (unknown location)\"",
               "fix (recommended):\n" + _FIX_PACKAGES)


def check_packages(r: _Report):
    locations = {}
    for name in _PACKAGES:
        try:
            version = md.version(name)
        except md.PackageNotFoundError:
            r.fail(f"package {name} is not installed", "pip install -r requirements.txt")
            continue
        locations[name] = _dist_dir(name)
        r.info(f"{name} {version}  ({locations[name]})")
    lg, pre = locations.get("langgraph"), locations.get("langgraph-prebuilt")
    if lg and pre and lg != pre:
        r.fail("langgraph and langgraph-prebuilt are installed in DIFFERENT folders (a split install)",
               f"langgraph        -> {lg}\nlanggraph-prebuilt -> {pre}\nfix:\n" + _FIX_PACKAGES)


def check_langgraph_import(r: _Report):
    try:
        from langgraph.prebuilt import InjectedState  # noqa: F401
        r.passed("from langgraph.prebuilt import InjectedState works")
        return
    except Exception as exc:  # noqa: BLE001
        problem = describe(exc)
    detail = ""
    try:
        spec = importlib.util.find_spec("langgraph.prebuilt")
        if spec is not None:
            detail = (f"\nlanggraph.prebuilt origin={spec.origin}, "
                      f"folders={list(spec.submodule_search_locations or [])}")
            if spec.origin is None:
                detail += "\n=> it is an EMPTY leftover folder (no __init__.py): a broken or mixed install"
    except Exception:  # noqa: BLE001
        pass
    r.fail(f"langgraph.prebuilt is broken: {problem}{detail}",
           "fix:\n    pip uninstall -y langgraph langgraph-prebuilt langgraph-checkpoint langgraph-sdk "
           "langgraph-checkpoint-sqlite\n    pip install -r requirements.txt\nor (cleanest) use a new virtual environment:\n"
           + _FIX_PACKAGES)


def check_vendored_tradingagents(r: _Report):
    try:
        from tradingagents.graph.trading_graph import TradingAgentsGraph  # noqa: F401
        import tradingagents
        r.passed(f"vendored TradingAgents {getattr(tradingagents, '__version__', '?')} imports "
                 f"(from {Path(tradingagents.__file__).parent})")
    except Exception as exc:  # noqa: BLE001
        r.fail(f"vendored TradingAgents failed to import: {describe(exc)}",
               "last frames of the error:\n" + "\n".join(traceback.format_exc().strip().splitlines()[-6:]))


def check_settings(r: _Report):
    from config.analysis_settings import M2Settings

    try:
        s = M2Settings.from_env()
    except Exception as exc:  # noqa: BLE001
        r.fail(f"settings could not be read: {describe(exc)}", "check the M2_* lines in your .env")
        return None
    r.info(f"settings: provider={s.llm_provider or '(TradingAgents default)'} quick={s.quick_model or '(default)'} "
           f"deep={s.deep_model or '(default)'} debug={s.debug}")
    provider = (s.llm_provider or "").lower()
    if not provider:
        r.warn("M2_LLM_PROVIDER is not set: the TradingAgents default provider will be used",
               "set M2_LLM_PROVIDER, M2_QUICK_MODEL, M2_DEEP_MODEL in .env")
    elif provider == "ollama":
        r.info("ollama needs no API key (the Ollama server must be running)")
    else:
        env_name = _KEY_FOR_PROVIDER.get(provider)
        if env_name is None:
            r.info(f"no known API key variable for provider {provider!r}; skipping the key check")
        elif os.getenv(env_name):
            r.passed(f"{env_name} is set")
        else:
            r.fail(f"{env_name} is not set (provider={provider})", f"add {env_name}=... to backend/.env")
    try:
        s.data_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=s.data_dir, delete=True):
            pass
        r.passed(f"data folder is writable: {s.data_dir}")
    except OSError as exc:
        r.fail(f"data folder is not writable: {s.data_dir} ({type(exc).__name__})", "set M2_DATA_DIR to a folder you can write to")
    kf = s.knowledge_path
    r.info(f"knowledge file: {kf} -> {'found, ' + str(kf.stat().st_size) + ' bytes' if kf.is_file() else 'not found (fine: no knowledge is used)'}")
    if s.fallback_configured:
        fb = s.fallback_provider.lower()
        r.info(f"fallback LLM: provider={fb} quick={s.fallback_quick_model} deep={s.fallback_deep_model}")
        fb_key = _KEY_FOR_PROVIDER.get(fb)
        if fb_key and not os.getenv(fb_key):
            r.fail(f"{fb_key} is not set (fallback provider={fb})", f"add {fb_key}=... to backend/.env")
        elif fb_key:
            r.passed(f"{fb_key} is set (fallback)")
    elif s.fallback_provider or s.fallback_quick_model or s.fallback_deep_model:
        r.warn("fallback LLM is only partly configured, so it is OFF",
               "set all three: M2_FALLBACK_PROVIDER, M2_FALLBACK_QUICK_MODEL, M2_FALLBACK_DEEP_MODEL")
    else:
        r.info("fallback LLM: not configured (optional)")
    r.info(f"dhan: enabled={s.dhan_enabled} use_by_default={s.dhan_use_by_default} "
           f"fallback_to_yahoo={s.dhan_fallback_to_yahoo} token_set={bool(os.getenv('DHAN_ACCESS_TOKEN'))}")
    return s


def check_online(r: _Report, settings):
    # 1. Yahoo
    try:
        import yfinance as yf

        rows = len(yf.Ticker("RELIANCE.NS").history(period="5d"))
        if rows:
            r.passed(f"Yahoo Finance returned {rows} daily rows for RELIANCE.NS")
        else:
            r.fail("Yahoo Finance returned no rows for RELIANCE.NS", "check your internet / firewall / proxy")
    except Exception as exc:  # noqa: BLE001
        r.fail(f"Yahoo Finance call failed: {describe(exc)}", "check your internet / firewall / proxy")

    # 2. LLM answer + tool calling, for each distinct model tier
    try:
        from config.analysis_profiles import get_profile
        from .service import TradingAgentsService
        from tradingagents.llm_clients.factory import create_tier_client

        service = TradingAgentsService(settings)
        configs = [("primary", service._build_config("RELIANCE.NS", get_profile("INTRADAY")))]
        if settings.fallback_configured:
            configs.append(("fallback", service._build_config("RELIANCE.NS", get_profile("INTRADAY"), fallback=True)))
    except Exception as exc:  # noqa: BLE001
        r.fail(f"could not prepare the LLM config: {describe(exc)}")
        return
    for label, config in configs:
        _check_llm(r, create_tier_client, label, config)


def _check_llm(r: _Report, create_tier_client, label: str, config: dict):
    seen = set()
    for tier in ("quick", "deep"):
        model = config[f"{tier}_think_llm"]
        if model in seen:
            continue
        seen.add(model)
        tag = f"{label}/{tier}"
        try:
            llm = create_tier_client(config, tier).get_llm()
        except Exception as exc:  # noqa: BLE001
            r.fail(f"[{tag}] cannot create the LLM client for {model}: {describe(exc)}")
            continue
        try:
            answer = llm.invoke("Reply with exactly one word: OK")
            r.passed(f"[{tag}] {model} answered: {str(getattr(answer, 'content', answer))[:40]!r}")
        except Exception as exc:  # noqa: BLE001
            r.fail(f"[{tag}] {model} call failed: {describe(exc)}",
                   "wrong key, wrong model name, no quota, or rate limit (429)")
            continue
        try:
            from langchain_core.tools import tool

            @tool
            def add_numbers(a: int, b: int) -> int:
                """Add two integers."""
                return a + b

            reply = llm.bind_tools([add_numbers]).invoke("What is 17 + 25? You must call the add_numbers tool.")
            calls = getattr(reply, "tool_calls", None) or []
            if calls and calls[0].get("name") == "add_numbers":
                r.passed(f"[{tag}] {model} supports TOOL CALLING (the agents need this)")
            else:
                r.fail(f"[{tag}] {model} did NOT call the tool: the agents will not work with this model",
                       "choose a model with reliable tool calling (set M2_QUICK_MODEL / M2_DEEP_MODEL)")
        except Exception as exc:  # noqa: BLE001
            r.fail(f"[{tag}] {model} tool-calling test failed: {describe(exc)}",
                   "this model/provider may not support tool calling: try another model")


def run(online: bool = False) -> int:
    r = _Report()
    print("== M2 doctor ==")
    check_python(r)
    check_packages(r)
    check_langgraph_import(r)
    check_vendored_tradingagents(r)
    settings = check_settings(r)
    if online and settings is not None and r.failures == 0:
        check_online(r, settings)
    elif online:
        r.warn("skipping the online checks until the FAIL lines above are fixed")
    print(f"== {'ALL CHECKS PASSED' if r.failures == 0 else str(r.failures) + ' problem(s) found'} ==")
    return 0 if r.failures == 0 else 1
