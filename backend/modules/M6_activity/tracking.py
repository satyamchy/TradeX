"""Observe module boundaries without changing their return or retry semantics."""

from contextlib import contextmanager
from functools import wraps
from inspect import iscoroutinefunction
from time import perf_counter
from uuid import UUID, uuid4

from .activity import log_activity
from .events import active, current_scope, fields, identifier, scope


def _inputs(source):
    inputs = fields(source, "candidate_id", "analysis_id", "position_id", "order_intent_id",
                    "symbol", "exchange", "execution_mode", "selection_mode", "horizon", "confirmed_open_quantity",
                    "average_price", "strategy_key", "side", "quantity", "requested_quantity",
                    "trigger_id", "trigger_reason", "exit_quantity")
    if isinstance(source, UUID):
        inputs["order_id"] = source
    inputs.update(fields(getattr(source, "rules", None), "stop_loss_price", "target_price"))
    return inputs


def _record_result(module, action, source, result, started):
    inputs = _inputs(source)
    if action in {"select", "manual_seed"}:
        candidates = result.candidates if action == "select" else [result]
        for item in candidates:
            log_activity(module, "selected", started=started, correlation=item.candidate_id,
                 symbol=item.instrument.symbol, inputs=inputs,
                 outputs={**fields(item, "candidate_id", "batch_id", "selection_mode", "validation_status"),
                          "reason": "MANUAL_SEED" if action == "manual_seed" else "USER_SELECTED"},
                 key=item.candidate_id)
        for index, rejection in enumerate(getattr(result, "rejections", [])):
            log_activity(module, "rejected", started=started, correlation=result.batch_id,
                 symbol=rejection.normalized_symbol, status="rejected", inputs=inputs, error=rejection.code,
                 outputs={"reason": rejection.code}, key=f"{result.batch_id}:{index}")
        return
    if action == "rank":
        if not result:
            log_activity(module, "rank", started=started, inputs={**inputs, **fields(source, "index", "limit")},
                 outputs={"count": 0})
        for item in result:
            log_activity(module, "ranked", started=started, symbol=item.symbol,
                 inputs={**inputs, **fields(source, "index", "limit")},
                 outputs=fields(item, "ltp", "score", "rsi", "volume_ratio", "percent_change",
                                "atr_percent", "vwap_deviation_percent"))
        return
    outputs = fields(result, "status", "action", "symbol", "candidate_id", "analysis_id",
                     "position_id", "order_intent_id", "tradeai_order_id", "decision_id",
                     "requested_quantity", "filled_quantity", "remaining_quantity", "average_fill_price",
                     "strategy_key", "reason_codes", "trigger_reason", "trigger_id", "is_new_trigger",
                     "current_price", "unrealized_pnl", "exit_quantity", "broker", "realized_pnl", "final_pnl")
    outputs.update({k: v for k, v in fields(getattr(result, "order_intent", None),
                   "position_id", "order_intent_id", "quantity", "reference_price", "stop_loss", "target",
                   "max_risk_amount", "side").items() if v is not None})
    if action == "exit_handoff":
        outputs.update(fields(result.decision, "decision_id", "status"))
        outputs.update(fields(result.execution, "tradeai_order_id", "filled_quantity"))
        outputs["deduplicated"] = result.deduplicated
    status = str(outputs.get("status") or "")
    error = None
    if status in {"REJECTED", "UNKNOWN", "DATA_UNAVAILABLE", "FAILED"}:
        error = status
        if status == "UNKNOWN" and getattr(result, "rejection_reason", None) in {
            "SUBMISSION_OUTCOME_UNKNOWN", "CANCEL_OUTCOME_UNKNOWN", "RECONCILIATION_UNAVAILABLE",
            "BROKER_UPDATE_INVALID_QUANTITY",
        }:
            error = result.rejection_reason
    stable = None
    if action == "queued":
        stable = result.analysis_id
    elif module == "M3":
        stable = result.decision_id
    elif module == "M4" and outputs.get("tradeai_order_id"):
        stable = f"{result.tradeai_order_id}:{result.status}:{result.filled_quantity}:{result.updated_at}"
    elif action == "exit_handoff":
        stable = f"{result.trigger_id}:{outputs.get('decision_id')}:{outputs.get('tradeai_order_id')}:{status}"
    elif action == "monitor" and result.market_data_at:
        stable = (f"{result.position_id}:{result.market_data_at}:{result.current_price}:"
                  f"{result.action}:{result.trigger_reason}:{source.confirmed_open_quantity}:{result.status}:"
                  f"{source.rules.version}:{source.rules.stop_loss_price}:{source.rules.target_price}")
    log_activity(module, action, started=started, inputs=inputs, outputs=outputs, error=error,
         status="rejected" if status == "REJECTED" else "error" if error else "ok",
         correlation=result.analysis_id if action == "queued" else None,
         symbol=getattr(result, "symbol", None), key=stable)


def _trace_for(source, owner):
    parent_owner, parent_trace, _ = current_scope()
    if parent_trace and (owner is None or parent_owner == owner):
        return parent_trace
    for field in ("analysis_id", "candidate_id", "position_id", "order_intent_id"):
        trace = identifier(getattr(source, field, None))
        if trace:
            return trace
    return identifier(source) or str(uuid4())


def observed(module, action):
    def decorate(fn):
        @contextmanager
        def capture(service, source=None, *args, **kwargs):
            source = source if source is not None else next(
                (kwargs[k] for k in ("request", "position", "order_id", "seed", "intent", "order", "evaluation") if k in kwargs), None)
            owner = kwargs.get("owner_id", getattr(service, "owner_id", None))
            # An outer workflow owns the lifecycle ID. Standalone calls fall back
            # to their own persisted identifiers for lookup by the timeline API.
            with scope(owner, _trace_for(source, owner), getattr(source, "symbol", None)):
                started = perf_counter()

                def finish(result):
                    if active():
                        try:
                            _record_result(module, action, source, result, started)
                        except Exception:
                            pass
                    return result

                try:
                    yield finish
                except Exception as exc:
                    try:
                        log_activity(module, action, status="error", started=started, inputs=_inputs(source),
                             error=type(exc).__name__)
                    except Exception:
                        pass
                    raise

        @wraps(fn)
        async def asynchronous(*args, **kwargs):
            with capture(*args, **kwargs) as finish:
                return finish(await fn(*args, **kwargs))

        @wraps(fn)
        def synchronous(*args, **kwargs):
            with capture(*args, **kwargs) as finish:
                return finish(fn(*args, **kwargs))

        return asynchronous if iscoroutinefunction(fn) else synchronous
    return decorate
