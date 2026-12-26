"""Best-effort activity recording. Logging failures never replay an operation."""

from contextlib import contextmanager
from datetime import datetime, timezone
from time import perf_counter
from uuid import NAMESPACE_URL, uuid4, uuid5

from config.logger import request_id_context

from .events import _clean, _sink, current_scope, identifier, label, stock


def log_activity(
    module,
    action,
    *,
    started=None,
    status="ok",
    inputs=None,
    outputs=None,
    error=None,
    correlation=None,
    symbol=None,
    key=None,
):
    try:
        owner, trace, ticker = current_scope()
        sink = _sink.get()
        if sink is None or owner is None:
            return
        trace = identifier(correlation) or trace or str(uuid4())
        event_id = (
            uuid5(NAMESPACE_URL, f"tradex/{owner}/{module}/{action}/{key}") if key is not None else uuid4()
        )
        sink.offer(
            (
                str(event_id),
                datetime.now(timezone.utc).isoformat(),
                int(owner),
                trace,
                stock(symbol) or ticker,
                module,
                action,
                status,
                round((perf_counter() - started) * 1000, 3) if started is not None else 0,
                _clean({**(inputs or {}), "request_id": request_id_context.get()}),
                _clean(outputs),
                label(error),
            )
        )
    except Exception:
        # A failed observer must never be mistaken for a failed trade.
        pass


@contextmanager
def operation(module, action, **inputs):
    started = perf_counter()
    output = {}
    try:
        yield output
    except Exception as exc:
        log_activity(module, action, started=started, inputs=inputs, status="error", error=type(exc).__name__)
        raise
    else:
        error = output.pop("error", None)
        log_activity(
            module,
            action,
            started=started,
            inputs=inputs,
            outputs=output,
            status="error" if error else "ok",
            error=error,
        )
