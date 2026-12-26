"""LangChain observation using its inherited callback interface."""

from contextlib import contextmanager
from contextvars import ContextVar
import re
from threading import Lock
from time import perf_counter

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.tracers.context import register_configure_hook

from .activity import log_activity
from .events import current_scope, scope


INDICATORS = frozenset(("rsi", "macd", "macds", "macdh", "boll", "boll_ub", "boll_lb", "atr",
                        "vwma", "vwap", "mfi", "close_10_ema", "close_50_sma", "close_200_sma"))
_callback = ContextVar("trade_activity_callback", default=None)
register_configure_hook(_callback, inheritable=True)


class ResearchObserver(BaseCallbackHandler):
    run_inline = True

    def __init__(self):
        self.context = current_scope()
        self.pending = {}
        self.lock = Lock()

    def _start(self, run_id, kind, inputs):
        with self.lock:
            self.pending[run_id] = (perf_counter(), kind, inputs)

    def on_llm_start(self, serialized, prompts, *, run_id, metadata=None, **kwargs):  # noqa: V107 - framework parameter
        meta = metadata or {}
        self._start(run_id, "llm_call", {"model": meta.get("ls_model_name"), "provider": meta.get("ls_provider")})

    def on_chat_model_start(self, serialized, messages, **kwargs):
        self.on_llm_start(serialized, None, **kwargs)

    def on_tool_start(self, serialized, input_str, *, run_id, inputs=None, **kwargs):  # noqa: V107 - framework parameter
        tool = (serialized or {}).get("name")
        data = {"tool": tool}
        if tool == "get_indicators" and isinstance(inputs, dict):
            names = str(inputs.get("indicator", "")).lower().split(",")
            data["indicators"] = sorted({name.strip() for name in names} & INDICATORS)
        self._start(run_id, "data_tool", data)

    def _end(self, run_id, outputs=None, error=None):
        with self.lock:
            entry = self.pending.pop(run_id, None)
        if entry:
            started, action, inputs = entry
            with scope(*self.context):
                log_activity("M2", action, started=started, inputs=inputs, outputs=outputs,
                     error=error, status="error" if error else "ok", key=run_id)

    def on_llm_end(self, response, *, run_id, **kwargs):
        output = {}
        generations = response.generations
        if generations and generations[0]:
            message = getattr(generations[0][0], "message", None)
            usage = getattr(message, "usage_metadata", None) or {}
            output = {k: usage.get(k) for k in ("input_tokens", "output_tokens", "total_tokens")}
            output["model"] = (getattr(message, "response_metadata", None) or {}).get("model_name")
        self._end(run_id, output)

    def on_tool_end(self, output, *, run_id, **kwargs):
        content = getattr(output, "content", output)
        error = None
        if getattr(output, "status", None) == "error":
            error = "TOOL_ERROR"
        elif isinstance(content, str) and content.lstrip().startswith(("NO_DATA_AVAILABLE", "DATA_UNAVAILABLE", "VENDOR_UNAVAILABLE")):
            error = "DATA_UNAVAILABLE"
        summary = {"result_length": len(content) if isinstance(content, (str, list, dict)) else None}
        if isinstance(content, str) and content.startswith("## Verified market data snapshot"):
            # Only numeric table cells and the verified row date cross into telemetry.
            # Ignore historical rows, narrative, missing values and user-supplied text.
            head = content[:8000].partition("### Recent verified closes")[0]
            for name, value in re.findall(r"^\| ([\w]+) \| ([-+\d.eE]+) \|$", head, re.M):
                key = name.lower()
                if key in INDICATORS or key in {"open", "high", "low", "close", "volume"}:
                    try:
                        summary[key] = float(value)
                    except ValueError:
                        pass
            summary["indicators"] = sorted(INDICATORS.intersection(summary))
            match = re.search(r"Latest trading row used: (\d{4}-\d{2}-\d{2})", head)
            if match:
                summary["market_row_date"] = match.group(1)
        self._end(run_id, summary, error)

    def on_retry(self, retry_state, *, run_id, **kwargs):
        attempt = getattr(retry_state, "attempt_number", None)
        with self.lock:
            entry = self.pending.get(run_id)
        if entry:
            started, action, inputs = entry
            with scope(*self.context):
                log_activity("M2", "retry", started=started, inputs={**inputs, "method": action},
                     outputs={"retry_attempt": attempt}, key=f"{run_id}/{attempt}")

    def on_llm_error(self, error, *, run_id, **kwargs):
        self._end(run_id, error=type(error).__name__)

    on_tool_error = on_llm_error


@contextmanager
def model_observer():
    token = _callback.set(ResearchObserver())
    try:
        yield
    finally:
        _callback.reset(token)
