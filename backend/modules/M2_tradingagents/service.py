"""Module 2 service: run the TradingAgents graph for a stock and return TradeX's JSON contract.

    Module 1 candidates / manual symbols
            |
            v
    TradingAgentsService.analyze()  ->  AnalysisResponse (JSON)  ->  Module 3

This module never places orders and never imports Modules 1, 3, 4 or 5.
"""

from __future__ import annotations

import asyncio
import copy
import logging
import re
import time
import traceback
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from modules.M6_activity.activity import operation
from modules.M6_activity.events import STANDALONE_OWNER, current_scope, scope
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from . import dhan_data
from .errors import describe, is_transient, redact
from .extract import build_research, map_rating, text
from .knowledge import AGENT_ID, FileKnowledgeProvider, KnowledgeDoc, KnowledgeError, KnowledgeProvider, render_block
from config.analysis_profiles import Profile, get_profile
from schemas.m2_analysis_schema import (
    AnalysisError,
    AnalysisRequest,
    AnalysisResponse,
    BatchAnalysisRequest,
    BatchAnalysisResponse,
    KnowledgeInfo,
    LLMInfo,
    failed_stub_fields,
    ist_today,
)
from config.analysis_settings import M2Settings
from .usage import reported_usage
from utils.tickers import base_symbol, exchange_of, is_indian

_DHAN_ID_RE = re.compile(r"^[0-9]{1,12}$")

logger = logging.getLogger("m2_tradingagents")

_ID_RE = re.compile(r"^ANL_[A-Za-z0-9_]+$")

# India-relevant macro/news searches (TradingAgents' defaults are Fed / ECB / S&P focused).
INDIA_NEWS_QUERIES = [
    "RBI monetary policy repo rate inflation India",
    "Nifty Sensex FII DII flows",
    "India GDP corporate earnings outlook",
    "crude oil rupee dollar exchange rate",
    "global markets geopolitical risk trade tariffs",
]


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _default_graph_factory(**kwargs):
    # Imported lazily: importing this module never loads LLM libraries or touches the network.
    from .graph import create_graph

    return create_graph(**kwargs)


class _RunFailed(Exception):
    """Internal: the graph could not finish (after retries)."""

    def __init__(self, error: BaseException, transient: bool):
        super().__init__(str(error))
        self.error, self.transient = error, transient


class TradingAgentsService:
    def __init__(
        self,
        settings: M2Settings | None = None,
        *,
        graph_factory: Callable[..., Any] | None = None,
        knowledge_provider: KnowledgeProvider | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self.settings = settings or M2Settings.from_env()
        self._graph_factory = graph_factory or _default_graph_factory
        self._sleep = sleep
        if knowledge_provider is None and self.settings.knowledge_enabled:
            knowledge_provider = FileKnowledgeProvider(
                self.settings.knowledge_path,
                max_chars=self.settings.knowledge_max_chars,
                required=self.settings.knowledge_file_is_explicit,
            )
        self._knowledge = knowledge_provider

    # ------------------------------------------------------------------ public API

    def analyze(self, request: AnalysisRequest) -> AnalysisResponse:
        """Run the full agent team on one stock (blocking; typically minutes)."""
        started_at = _utcnow()
        analysis_id = f"ANL_{started_at:%Y%m%d%H%M%S}_{uuid.uuid4().hex[:6]}"
        profile = get_profile(request.analysis_profile)
        analysts = list(request.analysts or profile.analysts)
        trade_date = request.analysis_date or ist_today()
        ticker = request.ticker
        warnings: list[str] = []

        dhan_plan, dhan_warnings = self._plan_dhan(request, ticker, analysis_id)
        warnings += dhan_warnings
        knowledge_doc, knowledge_block, knowledge_warnings = self._load_knowledge()
        warnings += knowledge_warnings

        config = self._build_config(ticker, profile, dhan_plan)
        llm = self._llm_info(config)
        base = dict(
            analysis_id=analysis_id,
            symbol=ticker,
            base_symbol=base_symbol(ticker),
            exchange=exchange_of(ticker, request.exchange),
            security_id=request.security_id,
            analysis_profile=profile.name,
            analysis_date=trade_date,
            analysts=analysts,
            llm=llm,
            knowledge=(KnowledgeInfo(source=knowledge_doc.source, version=knowledge_doc.version,
                                     chars=knowledge_doc.chars, truncated=knowledge_doc.truncated)
                       if knowledge_doc else None),
        )
        logger.info("[%s] step 1/4 plan: analysing %s (%s, analysts=%s, prices=%s, knowledge=%s)", analysis_id, ticker,
                    profile.name, analysts, "dhan" if dhan_plan else "yahoo",
                    knowledge_doc.version if knowledge_doc else "none")

        if dhan_plan:
            dhan_data.install()
            dhan_data.begin_run(analysis_id)
        failure: _RunFailed | None = None
        graph = state = raw_rating = None
        fallback_ready = self.settings.fallback_configured
        with reported_usage() as usage:
            try:
                try:
                    # With a fallback LLM configured, do not restart the whole run on the primary provider:
                    # per-call retries already waited out any rate limit, so go straight to the fallback.
                    graph, state, raw_rating = self._execute(
                        analysis_id, ticker, trade_date, analysts, config, knowledge_block, warnings,
                        max_retries=0 if fallback_ready else None)
                except _RunFailed as primary_failure:
                    if not (fallback_ready and self._should_fall_back(primary_failure.error)):
                        raise
                    primary_name = config.get("llm_provider")
                    config = self._build_config(ticker, profile, dhan_plan, fallback=True)
                    base["llm"] = self._llm_info(config)
                    warnings.append(f"LLM_FALLBACK: {primary_name} failed ({describe(primary_failure.error)[:200]}); "
                                    f"re-ran with {config.get('llm_provider')}")
                    logger.warning("[%s] primary LLM (%s) failed: %s -> re-running with fallback %s (%s / %s)",
                                   analysis_id, primary_name, describe(primary_failure.error)[:160],
                                   config.get("llm_provider"), config.get("quick_think_llm"), config.get("deep_think_llm"))
                    graph, state, raw_rating = self._execute(
                        analysis_id, ticker, trade_date, analysts, config, knowledge_block, warnings)
            except _RunFailed as exc:
                failure = exc
            finally:
                stats = dhan_data.end_run(analysis_id) if dhan_plan else None

        base["reported_tokens"] = usage or None
        data_source = self._data_source(dhan_plan, stats)
        if stats and stats.failures:
            label = "DHAN_FALLBACK" if dhan_plan.fallback else "DHAN_ERROR"
            warnings += [f"{label}: {message}" for message in stats.failures[:3]]

        if failure is not None:
            exc = failure.error
            logger.error("[%s] analysis failed: %s", analysis_id, describe(exc))
            return self._finish(AnalysisResponse(
                **base, status="FAILED", data_source=data_source, warnings=warnings,
                error=AnalysisError(type=type(exc).__name__, message=describe(exc), transient=failure.transient),
                started_at=started_at, completed_at=_utcnow(), duration_seconds=0,
            ), started_at)

        logger.info("[%s] step 4/4 extracting the result and saving it", analysis_id)
        rating = map_rating(raw_rating)
        if data_source == "DHAN_FAILED":
            # Dhan prices were required, could not be read and fallback is off: the agents had no price
            # data, so the rating cannot be trusted. Fail closed.
            rating = "REVIEW"
            warnings.append("DHAN_DATA_UNAVAILABLE: analysis ran without Dhan prices and fallback is off; treat as REJECT")
        elif rating == "REVIEW":
            warnings.append("UPSTREAM_RATING_REVIEW: no readable rating; treat as REJECT")
        note = text(state.get("memory_note")) if hasattr(state, "get") else None
        if note:
            warnings.append(f"MEMORY_NOTE: {note[:300]}")

        report_path = self._save_report(graph, state, ticker, analysis_id, warnings)
        response = AnalysisResponse(
            **base,
            status="COMPLETED",
            rating=rating,
            source_rating=str(raw_rating) if raw_rating is not None else None,
            final_decision=text(state.get("final_trade_decision")),
            research=build_research(state),
            data_source=data_source,
            warnings=warnings,
            report_path=report_path,
            started_at=started_at, completed_at=_utcnow(), duration_seconds=0,
        )
        logger.info("[%s] %s -> %s (source rating %s, prices %s)", analysis_id, ticker, rating, raw_rating, data_source)
        return self._finish(response, started_at)

    async def analyze_async(self, request: AnalysisRequest) -> AnalysisResponse:
        """For FastAPI/async callers: runs the blocking analysis in a worker thread."""
        return await asyncio.to_thread(self.analyze, request)

    def analyze_many(self, batch: BatchAnalysisRequest) -> BatchAnalysisResponse:
        """Analyse many stocks. One bad symbol or failed run never stops the others."""
        items = batch.items()

        def analyze_item(item) -> AnalysisResponse:
            stock, shared = item
            try:
                request = AnalysisRequest(
                    symbol=stock.symbol, exchange=stock.exchange, security_id=stock.security_id, **shared
                )
            except (ValidationError, ValueError) as exc:
                return self._invalid_response(stock.symbol, stock.exchange, stock.security_id, shared, exc)
            return self.analyze(request)

        def run_one(item):
            if current_scope()[0] != STANDALONE_OWNER:
                return analyze_item(item)
            with scope(STANDALONE_OWNER, uuid.uuid4(), item[0].symbol):
                with operation("M2", "standalone_analysis", profile_key=batch.analysis_profile) as activity:
                    result = analyze_item(item)
                    activity.update(engine_reference=result.analysis_id, direction=result.rating,
                                    status=result.status, data_source=result.data_source)
                    if result.status == "FAILED":
                        activity["error"] = "ANALYSIS_FAILED"
                    return result

        workers = min(self.settings.max_parallel, len(items))
        if workers <= 1:
            results = [run_one(item) for item in items]
        else:
            with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="m2") as pool:
                pending = [pool.submit(copy_context().run, run_one, item) for item in items]
                results = [job.result() for job in pending]

        completed = sum(r.status == "COMPLETED" for r in results)
        failed = len(results) - completed
        status = "SUCCESS" if failed == 0 else ("FAILED" if completed == 0 else "PARTIAL")
        return BatchAnalysisResponse(status=status, total=len(results), completed=completed,
                                     failed=failed, results=results)

    async def analyze_many_async(self, batch: BatchAnalysisRequest) -> BatchAnalysisResponse:
        return await asyncio.to_thread(self.analyze_many, batch)

    def get_result(self, analysis_id: str) -> AnalysisResponse | None:
        if not _ID_RE.match(analysis_id):
            return None
        path = self._results_dir() / f"{analysis_id}.json"
        if not path.is_file():
            return None
        return AnalysisResponse.model_validate_json(path.read_text(encoding="utf-8"))

    def list_results(self, limit: int = 50) -> list[AnalysisResponse]:
        files = sorted(self._results_dir().glob("ANL_*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
        return [AnalysisResponse.model_validate_json(p.read_text(encoding="utf-8")) for p in files[:limit]]

    # ----------------------------------------------------------------- internals

    def _execute(self, analysis_id, ticker, trade_date, analysts, config, knowledge_block, warnings,
                 max_retries=None):
        """Build the graph and run it, retrying transient provider errors. Raises _RunFailed."""
        attempt = 0
        limit = self.settings.max_retries if max_retries is None else max_retries
        while True:
            stage = "creating the graph and LLM clients"
            try:
                logger.info("[%s] step 2/4 %s (provider=%s, quick=%s, deep=%s)", analysis_id, stage,
                            config.get("llm_provider"), config.get("quick_think_llm"), config.get("deep_think_llm"))
                kwargs = dict(selected_analysts=analysts, debug=self.settings.debug, config=config)
                if knowledge_block:
                    kwargs["knowledge_block"] = knowledge_block
                graph = self._graph_factory(**kwargs)
                stage = "running the agents"
                logger.info("[%s] step 3/4 %s for %s on %s (takes minutes%s)", analysis_id, stage, ticker,
                            trade_date, "" if self.settings.debug else "; add --debug to watch every agent")
                with operation("M2", "graph_attempt", attempt=attempt + 1, provider=config.get("llm_provider")):
                    state, raw_rating = graph.propagate(ticker, trade_date.isoformat())
                return graph, state, raw_rating
            except Exception as exc:  # noqa: BLE001 - provider/network errors are many and varied
                transient = is_transient(exc)
                if transient and attempt < limit:
                    delay = self.settings.retry_backoff_seconds * (2 ** attempt)
                    attempt += 1
                    warnings.append(f"RETRY_{attempt}: {type(exc).__name__}")
                    logger.warning("[%s] transient failure (%s); retry %d in %.0fs",
                                   analysis_id, type(exc).__name__, attempt, delay)
                    self._sleep(delay)
                    continue
                self._explain_failure(analysis_id, stage, exc)
                raise _RunFailed(exc, transient) from exc

    @staticmethod
    def _should_fall_back(exc: BaseException) -> bool:
        """Would another LLM provider plausibly help? Not for code/package bugs: those fail the same way."""
        return not isinstance(exc, (ImportError, TypeError, AttributeError, KeyError, NotImplementedError))

    def _explain_failure(self, analysis_id: str, stage: str, exc: BaseException) -> None:
        """Say exactly which step failed and save the full traceback to a file (secrets removed)."""
        trace = redact("".join(traceback.format_exception(exc)))
        path = None
        try:
            folder = self.settings.data_dir / "logs"
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / f"{analysis_id}.traceback.txt"
            path.write_text(trace, encoding="utf-8")
        except OSError:
            path = None
        hint = (" | a package is broken or missing: run  python -m modules.M2_tradingagents doctor"
                if isinstance(exc, ImportError) else "")
        logger.error("[%s] FAILED while %s: %s%s%s", analysis_id, stage, describe(exc), hint,
                     f" | full traceback: {path}" if path else "")
        if self.settings.debug:
            logger.error("[%s] traceback:\n%s", analysis_id, trace)

    def _plan_dhan(self, request: AnalysisRequest, ticker: str, analysis_id: str):
        """Decide whether this run reads prices from Dhan. Returns (plan or None, warnings)."""
        s = self.settings
        wanted = s.dhan_use_by_default if request.use_dhan is None else request.use_dhan
        if not wanted:
            return None, []
        if not s.dhan_enabled:
            return None, ["DHAN_DISABLED: Dhan prices were requested but M2_DHAN_ENABLED is not true; using Yahoo"]
        if not is_indian(ticker):
            return None, ["DHAN_SKIPPED: only NSE/BSE symbols can use Dhan prices; using Yahoo"]
        if not request.security_id or not _DHAN_ID_RE.match(str(request.security_id)):
            return None, ["DHAN_SKIPPED: a numeric security_id (from Module 1) is required; using Yahoo"]
        if not dhan_data.has_credentials():
            return None, ["DHAN_SKIPPED: DHAN_ACCESS_TOKEN is not set; using Yahoo"]
        plan = dhan_data.DhanPlan(
            ticker=ticker, security_id=str(request.security_id),
            exchange_segment=dhan_data.SEGMENTS[exchange_of(ticker, request.exchange)],
            fallback=s.dhan_fallback_to_yahoo, run_id=analysis_id,
            base_url=s.dhan_base_url, timeout=s.dhan_timeout_seconds,
        )
        return plan, []

    @staticmethod
    def _data_source(plan, stats) -> str:
        if plan is None:
            return "YAHOO"
        if stats is not None and stats.failures:
            return "DHAN_WITH_YAHOO_FALLBACK" if plan.fallback else "DHAN_FAILED"
        return "DHAN"

    def _load_knowledge(self):
        """(doc, block for the prompts, warnings). A broken knowledge file never stops an analysis."""
        if self._knowledge is None:
            return None, None, []
        try:
            doc: KnowledgeDoc | None = self._knowledge.get(AGENT_ID)
        except KnowledgeError as exc:
            logger.warning("knowledge unavailable: %s", exc)
            return None, None, [f"KNOWLEDGE_UNAVAILABLE: {describe(exc)}"]
        if doc is None:
            return None, None, []
        warnings = [f"KNOWLEDGE_TRUNCATED: only the first {doc.chars} characters were used "
                    f"(limit M2_KNOWLEDGE_MAX_CHARS)"] if doc.truncated else []
        return doc, render_block(doc), warnings

    def _build_config(self, ticker: str, profile: Profile, dhan_plan=None, *, fallback: bool = False) -> dict:
        """Start from TradingAgents' own defaults and apply ONLY what TradeX chooses."""
        from tradingagents.default_config import build_default_config

        s = self.settings
        cfg = copy.deepcopy(build_default_config())
        if fallback:
            # The fallback LLM replaces the primary completely: its own provider and models, and none of the
            # primary's per-tier providers or endpoint URLs (those belong to the primary provider).
            cfg["llm_provider"] = s.fallback_provider
            cfg["quick_think_llm"] = s.fallback_quick_model
            cfg["deep_think_llm"] = s.fallback_deep_model
            for key in ("quick_think_provider", "deep_think_provider", "backend_url",
                        "quick_think_backend_url", "deep_think_backend_url"):
                cfg[key] = None
        else:
            if s.llm_provider:
                cfg["llm_provider"] = s.llm_provider
            if s.quick_model:
                cfg["quick_think_llm"] = s.quick_model
            if s.deep_model:
                cfg["deep_think_llm"] = s.deep_model
            if s.quick_provider:
                cfg["quick_think_provider"] = s.quick_provider
            if s.deep_provider:
                cfg["deep_think_provider"] = s.deep_provider
            if s.backend_url:
                cfg["backend_url"] = s.backend_url

        cfg["max_debate_rounds"] = profile.debate_rounds
        cfg["max_risk_discuss_rounds"] = profile.risk_rounds
        cfg["max_tool_rounds"] = profile.max_tool_rounds
        cfg["checkpoint_enabled"] = False
        cfg["llm_max_retries"] = s.llm_max_retries   # per-call retries: a rate limit waits and continues, it does not restart the run

        # Everything TradingAgents writes stays under this module's data dir.
        data = s.data_dir
        cfg["results_dir"] = str(data / "logs")
        cfg["data_cache_dir"] = str(data / "cache")
        cfg["memory_log_path"] = str(data / "memory" / "trading_memory.md")

        vendors = dict(cfg.get("data_vendors", {}))
        if is_indian(ticker):
            cfg["global_news_queries"] = list(INDIA_NEWS_QUERIES)
            vendors["fundamental_data"] = "yfinance"      # SEC EDGAR has no NSE/BSE filers; go straight to Yahoo
        if dhan_plan is not None:
            cfg["m2_dhan"] = asdict(dhan_plan)             # no secrets: upstream copies this config into its reports
            vendors["core_stock_apis"] = "dhan,yfinance" if dhan_plan.fallback else "dhan"
        cfg["data_vendors"] = vendors
        return cfg

    @staticmethod
    def _llm_info(cfg: dict) -> LLMInfo:
        provider = cfg.get("llm_provider")
        return LLMInfo(
            provider=provider,
            quick_provider=cfg.get("quick_think_provider") or provider,
            deep_provider=cfg.get("deep_think_provider") or provider,
            quick_model=cfg.get("quick_think_llm"),
            deep_model=cfg.get("deep_think_llm"),
        )

    def _save_report(self, graph, state, ticker: str, analysis_id: str, warnings: list[str]) -> str | None:
        if not self.settings.save_reports:
            return None
        try:
            report_dir = self.settings.data_dir / "reports" / analysis_id
            report_dir.mkdir(parents=True, exist_ok=True)
            graph.save_reports(dict(state), ticker, save_path=report_dir, html=True)
            for name in ("complete_report.html", "complete_report.md"):
                if (report_dir / name).is_file():
                    return (report_dir / name).relative_to(self.settings.data_dir).as_posix()
            warnings.append("REPORT_SAVE_FAILED: no report file was produced")
        except Exception as exc:  # noqa: BLE001 - a missing HTML report must not lose the analysis
            warnings.append(f"REPORT_SAVE_FAILED: {type(exc).__name__}")
            logger.warning("[%s] report save failed: %s", analysis_id, describe(exc))
        return None

    def _results_dir(self) -> Path:
        return self.settings.data_dir / "results"

    def _finish(self, response: AnalysisResponse, started_at: datetime) -> AnalysisResponse:
        """Stamp timing and persist the JSON result (best effort)."""
        completed_at = _utcnow()
        response = response.model_copy(update={
            "started_at": started_at,
            "completed_at": completed_at,
            "duration_seconds": round((completed_at - started_at).total_seconds(), 2),
        })
        try:
            directory = self._results_dir()
            directory.mkdir(parents=True, exist_ok=True)
            tmp = directory / f".{response.analysis_id}.tmp"
            tmp.write_text(response.model_dump_json(indent=2), encoding="utf-8")
            tmp.replace(directory / f"{response.analysis_id}.json")
        except OSError as exc:
            logger.error("[%s] could not persist result: %s", response.analysis_id, describe(exc))
        return response

    def _invalid_response(self, symbol, exchange, security_id, shared, exc) -> AnalysisResponse:
        """A FAILED entry for a request that never validated (bad symbol/profile/date)."""
        now = _utcnow()
        message = "; ".join(e.get("msg", "invalid") for e in exc.errors()) if isinstance(exc, ValidationError) else str(exc)
        stub = failed_stub_fields(symbol, exchange)
        try:
            profile_name = get_profile(shared.get("analysis_profile") or "INTRADAY").name
        except ValueError:
            profile_name = str(shared.get("analysis_profile"))
        return AnalysisResponse(
            analysis_id=f"ANL_{now:%Y%m%d%H%M%S}_{uuid.uuid4().hex[:6]}",
            security_id=security_id, status="FAILED",
            analysis_profile=profile_name,
            analysis_date=shared.get("analysis_date") or ist_today(),
            error=AnalysisError(type="InvalidRequest", message=message[:500], transient=False),
            started_at=now, completed_at=now, duration_seconds=0, **stub,
        )
