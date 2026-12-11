"""Authenticated, owner-scoped reads. All routes run in FastAPI's thread pool."""

from collections import defaultdict
from contextlib import contextmanager
from datetime import timezone
import json
import sqlite3
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import AwareDatetime
from sqlalchemy import literal, select, union_all

from app.auth import current_user
from modules.M1_stock_selection.models import StockCandidateRecord as Candidate, CandidateBatchRecord as Batch
from modules.M2_tradingagents.analysis.models import AnalysisRunRecord as Analysis
from modules.M2_tradingagents.jobs.models import AnalysisJobRecord as Job
from modules.M3_decision_engine.models import DecisionRecord as Decision, OrderIntentRecord as Intent
from modules.M4_execution.models import ExecutionEventRecord as OrderEvent, ExecutionOrderRecord as Order
from modules.M5_position_monitoring.models import PositionTriggerRecord as Trigger
from .events import STANDALONE_OWNER
from .performance import evaluate, value


router = APIRouter(prefix="/activity", tags=["M6 activity and performance"])
Module = Literal["M1", "M2", "M3", "M4", "M5"]


def owner_id(request: Request, source: Literal["account", "cli"] = "account"):
    user = current_user(request)
    if source == "cli":
        if user["role"] != "admin":
            raise HTTPException(403, "Administrator access required for standalone CLI activity")
        return STANDALONE_OWNER
    return int(user["id"])


@contextmanager
def reader(request):
    try:
        with request.app.state.activity_store.reader() as db:
            yield db
    except (sqlite3.Error, AttributeError) as exc:
        raise HTTPException(503, "Activity database unavailable") from exc


def window(after: AwareDatetime | None = None, before: AwareDatetime | None = None):
    if after and before and after >= before:
        raise HTTPException(422, "after must precede before")
    return {op: t.astimezone(timezone.utc).isoformat() for op, t in
            (("timestamp >= ?", after), ("timestamp < ?", before)) if t is not None}


def where(owner, dates, module=None):
    filters = {"owner = ?": owner, **dates}
    if module:
        filters["module = ?"] = module
    return " AND ".join(filters), list(filters.values())


def page(db, filters, args, limit, offset, *, chronological=False):
    order = "ASC" if chronological else "DESC"
    sql = f"""SELECT event_id, timestamp, correlation_id, symbol, module, action, status, duration_ms,
                     input, output, error FROM activity WHERE {filters}
              ORDER BY timestamp {order}, rowid {order} LIMIT ? OFFSET ?"""
    result = []
    for row in db.execute(sql, [*args, limit, offset]):
        event = dict(row)
        for name in ("input", "output"):
            event[name] = json.loads(event[name])
        result.append(event)
    return result


@router.get("")
def activities(request: Request, owner: int = Depends(owner_id), dates: dict = Depends(window),
               module: Module | None = None, symbol: str | None = Query(None, max_length=32),
               limit: int = Query(100, ge=1, le=500), offset: int = Query(0, ge=0)):
    filters, args = where(owner, dates, module)
    if symbol:
        filters += " AND symbol = ?"
        args.append(symbol.strip().upper())
    with reader(request) as db:
        return page(db, filters, args, limit, offset)


@router.get("/errors")
def errors(request: Request, owner: int = Depends(owner_id), dates: dict = Depends(window),
           module: Module | None = None, limit: int = Query(100, ge=1, le=500), offset: int = Query(0, ge=0)):
    filters, args = where(owner, dates, module)
    with reader(request) as db:
        return page(db, filters + " AND status IN ('error','rejected')", args, limit, offset)


@router.get("/durations")
def durations(request: Request, owner: int = Depends(owner_id), dates: dict = Depends(window),
              module: Module | None = None):
    filters, args = where(owner, dates, module)
    with reader(request) as db:
        return [dict(row) for row in db.execute(f"""SELECT module, action, COUNT(*) AS events,
            ROUND(AVG(duration_ms),3) AS mean_ms, MAX(duration_ms) AS max_ms FROM activity
            WHERE {filters} GROUP BY module, action ORDER BY module, action""", args)]


def linked_ids(session, owner, analysis_id):
    candidate = session.scalar(select(Analysis.candidate_id).join(Job, Job.analysis_id == Analysis.analysis_id)
                               .where(Analysis.analysis_id == analysis_id, Job.created_by_user_id == owner))
    if not candidate:
        raise HTTPException(404, "Analysis not found")
    links = {analysis_id, candidate}
    position = value(Intent.intent_json, "position_id")
    entries = (select(position).join(Decision, Intent.decision_id == Decision.decision_id)
               .where(Intent.owner_id == owner, Decision.owner_id == owner, Decision.analysis_id == analysis_id,
                      position.is_not(None)))
    rows = (select(Intent.order_intent_id, Decision.decision_id, position, Order.tradeai_order_id)
            .join(Decision, Intent.decision_id == Decision.decision_id)
            .outerjoin(Order, (Order.order_intent_id == Intent.order_intent_id) & (Order.owner_id == owner))
            .where(Intent.owner_id == owner, Decision.owner_id == owner,
                   (Decision.analysis_id == analysis_id) | position.in_(entries)))
    for row in session.execute(rows):
        links.update(x for x in row if x)
    return sorted(links)


def persisted_events(session, owner, correlation, links, limit, offset):
    """Read original domain records even if fine-grained activity has expired."""
    def event(time, module, action, entity, status):
        return select(time.label("timestamp"), literal(module).label("module"), literal(action).label("action"),
                      entity.label("entity_id"), status.label("status"))

    seed = event(Candidate.created_at, "M1", "selected", Candidate.candidate_id, Candidate.validation_status)
    seed = seed.join(Batch, Candidate.batch_id == Batch.batch_id).where(
        Batch.created_by_user_id == owner, Candidate.candidate_id.in_(links))
    job = event(Job.created_at, "M2", "queued", Job.analysis_id, literal("PENDING")).where(
        Job.created_by_user_id == owner, Job.analysis_id == correlation)
    analysis = event(Job.updated_at, "M2", "job_state", Job.analysis_id, Job.status).where(
        Job.created_by_user_id == owner, Job.analysis_id == correlation, Job.status != "PENDING")
    decisions = event(Decision.created_at, "M3", "decision", Decision.decision_id, Decision.status).where(
        Decision.owner_id == owner, (Decision.analysis_id == correlation) | Decision.decision_id.in_(links))
    orders = event(OrderEvent.occurred_at, "M4", "order_state", OrderEvent.tradeai_order_id, OrderEvent.status)
    orders = orders.join(Order, Order.tradeai_order_id == OrderEvent.tradeai_order_id).where(
        Order.owner_id == owner, Order.tradeai_order_id.in_(links))
    triggers = event(Trigger.created_at, "M5", "trigger", Trigger.trigger_id, Trigger.trigger_reason).where(
        Trigger.position_id.in_(links))
    history = union_all(seed, job, analysis, decisions, orders, triggers).subquery()
    rows = session.execute(select(history).order_by(history.c.timestamp, history.c.module, history.c.entity_id,
                                                   history.c.status).limit(limit).offset(offset)).mappings()
    result = []
    for row in rows:
        stamp = row["timestamp"]
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=timezone.utc)
        result.append(dict(row, timestamp=stamp.astimezone(timezone.utc), correlation_id=correlation))
    return result


@router.get("/timeline/{analysis_id}")
def timeline(analysis_id: UUID, request: Request, owner: int = Depends(owner_id),
             view: Literal["activity", "records"] = "activity",
             limit: int = Query(200, ge=1, le=500), offset: int = Query(0, ge=0)):
    correlation = str(analysis_id)
    links = [correlation]
    if owner != STANDALONE_OWNER:
        with request.app.state.db_session_factory() as session:
            links = linked_ids(session, owner, correlation)
            if view == "records":
                return {"correlation_id": correlation, "events": persisted_events(
                    session, owner, correlation, links, limit, offset)}
    elif view == "records":
        raise HTTPException(422, "Standalone research uses the activity view")
    with reader(request) as db:
        # The seed exists before M2 allocates an analysis ID. A candidate can be
        # reused, so include its selection and never another analysis for it.
        rows = page(db, "owner = ? AND correlation_id IN (SELECT value FROM json_each(?))",
                    [owner, json.dumps(links)], limit, offset, chronological=True)
    for event in rows:
        event["correlation_id"] = correlation
    return {"correlation_id": correlation, "events": rows}


@router.get("/usage")
def usage(request: Request, owner: int = Depends(owner_id), dates: dict = Depends(window)):
    filters, args = where(owner, dates)
    with reader(request) as db:
        rows = db.execute(f"""SELECT module, action, COALESCE(json_extract(output,'$.model'),
                json_extract(input,'$.model'),json_extract(input,'$.provider'),'unknown') AS source,
                COALESCE(json_extract(input,'$.method'),json_extract(input,'$.tool'),action) AS operation,
                COUNT(*) AS calls, SUM(status='error') AS failures,
                COUNT(json_extract(output,'$.total_tokens')) AS calls_reporting_tokens,
                SUM(json_extract(output,'$.input_tokens')) AS input_tokens,
                SUM(json_extract(output,'$.output_tokens')) AS output_tokens,
                SUM(json_extract(output,'$.total_tokens')) AS total_tokens
            FROM activity WHERE {filters} AND action IN ('api_call','vendor_fetch','data_tool','llm_call')
            GROUP BY module,action,source,operation ORDER BY module,action,source,operation""", args)
        return [dict(row) for row in rows]


@router.get("/performance")
def performance(request: Request, owner: int = Depends(owner_id),
                mode: Literal["PAPER", "LIVE"] = "PAPER", min_samples: int = Query(3, ge=1, le=10000)):
    features = defaultdict(lambda: defaultdict(set))
    available = True
    try:
        with request.app.state.activity_store.reader() as db:
            rows = db.execute("SELECT analysis_id, dimension, name FROM analysis_features WHERE owner=?", (owner,))
            for correlation, dimension, name in rows:
                features[correlation][dimension].add(name)
    except (sqlite3.Error, AttributeError):
        available = False
    with request.app.state.db_session_factory() as session:
        report = evaluate(session, owner, mode, features, min_samples)
    return {**report, "feature_history_available": available}


@router.get("/health")
def health(request: Request, owner: int = Depends(owner_id)):
    store = request.app.state.activity_store
    return {"writer_ready": bool(store and store.ready.is_set() and store.thread.is_alive()),
            "dropped_events_process_total": store.dropped if store else None,
            "retention_days": 90}
