"""Small producer interface. Trading code never waits for a telemetry write."""

from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
from decimal import Decimal
from enum import Enum
import math
import re
from time import perf_counter
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

from app.shared.logging import request_id_context


_context = ContextVar("trade_activity", default=(None, None, None))
STANDALONE_OWNER = -1
_sink = ContextVar("activity_sink", default=None)
_label = re.compile(r"[A-Za-z0-9][A-Za-z0-9_./:& -]{0,63}\Z")
_symbol = re.compile(r"[A-Z0-9][A-Z0-9&.-]{0,31}\Z")
_credential = re.compile(r"sk-|key-|bearer|password|secret|token|eyJ|AIza|AKIA|gh[pousr]_", re.I)


def install(sink):
    return _sink.set(sink)


def restore(token):
    _sink.reset(token)


def identifier(value):
    try:
        return str(UUID(str(value)))
    except (ValueError, TypeError, AttributeError):
        return None


def label(value):
    """Only use for configured names and internal codes, never free-form text."""
    if isinstance(value, Enum):
        value = value.value
    if isinstance(value, str) and _label.fullmatch(value) and not _credential.search(value):
        return value
    return None


def stock(value):
    return value if label(value) and _symbol.fullmatch(value) else None


@contextmanager
def scope(owner=None, correlation=None, symbol=None):
    parent, trace, ticker = _context.get()
    if owner is not None and owner != parent:
        trace = ticker = None
    token = _context.set((owner if owner is not None else parent,
                          identifier(correlation) or trace, stock(symbol) or ticker))
    try:
        yield
    finally:
        _context.reset(token)


def current_scope():
    return _context.get()


def active():
    return _sink.get() is not None and _context.get()[0] is not None


def fields(obj, *names):
    """Project declared fields only. Never serialize request/response objects."""
    return {key: getattr(obj, key, None) for key in names}


_fields = frozenset("""
    exchange count request_id candidate_id analysis_id decision_id batch_id position_id trigger_id order_id order_intent_id
    tradeai_order_id execution_mode selection_mode horizon confirmed_open_quantity average_price strategy_key
    strategy_version side quantity requested_quantity stop_loss_price target_price validation_status reason index
    limit ltp score rsi volume_ratio percent_change atr_percent vwap_deviation_percent status action symbol
    filled_quantity remaining_quantity average_fill_price reason_codes trigger_reason is_new_trigger current_price
    unrealized_pnl exit_quantity broker realized_pnl final_pnl reference_price stop_loss target max_risk_amount
    deduplicated engine_reference attempt profile_key selected_analysts direction source_rating quick_model deep_model input_tokens output_tokens
    total_tokens model provider tool method indicators result_length http_status market_row_date market_open
    open high low close volume risk_per_share risk_budget quantity_by_risk quantity_by_value cash_cap
    data_source verified_at look_back_days macd macds macdh atr vwma vwap mfi close_10_ema close_50_sma
    close_200_sma boll boll_lb boll_ub retry_attempt
""".split())


def _clean(data):
    result = {}
    for key, value in (data or {}).items():
        if key not in _fields or value is None:
            continue
        if isinstance(value, (tuple, list)):
            result[key] = [name for item in value[:32] if (name := label(item))]
        elif key.endswith("_id"):
            if parsed := identifier(value):
                result[key] = parsed
        elif isinstance(value, (int, float, Decimal)):
            if math.isfinite(value):
                result[key] = float(value) if isinstance(value, Decimal) else value
        elif key == "symbol":
            if parsed := stock(value):
                result[key] = parsed
        elif name := label(value):
            result[key] = name
    return result


def emit(module, action, *, started=None, status="ok", inputs=None, outputs=None,
         error=None, correlation=None, symbol=None, key=None):
    try:
        owner, trace, ticker = _context.get()
        sink = _sink.get()
        if sink is None or owner is None:
            return
        trace = identifier(correlation) or trace or str(uuid4())
        event_id = uuid5(NAMESPACE_URL, f"tradex/{owner}/{module}/{action}/{key}") if key is not None else uuid4()
        sink.offer((str(event_id), datetime.now(timezone.utc).isoformat(),
                     int(owner), trace, stock(symbol) or ticker, module, action, status,
                     round((perf_counter() - started) * 1000, 3) if started is not None else 0,
                     _clean({**(inputs or {}), "request_id": request_id_context.get()}), _clean(outputs), label(error)))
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
        emit(module, action, started=started, inputs=inputs, status="error", error=type(exc).__name__)
        raise
    else:
        error = output.pop("error", None)
        emit(module, action, started=started, inputs=inputs, outputs=output,
             status="error" if error else "ok", error=error)
