"""Owner-scoped activity queries and lifecycle projections."""
from datetime import timezone
import json
from sqlalchemy import literal, select, union_all

from models.candidate import StockCandidateRecord as Candidate, CandidateBatchRecord as Batch
from models.analysis import AnalysisRunRecord as Analysis
from models.analysis_job import AnalysisJobRecord as Job
from models.decision import DecisionRecord as Decision, OrderIntentRecord as Intent
from models.order import ExecutionEventRecord as OrderEvent, ExecutionOrderRecord as Order
from models.position_trigger import PositionTriggerRecord as Trigger
from models.fill import value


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


def activities(db, owner, dates, module, symbol, limit, offset):
    filters, args = where(owner, dates, module)
    if symbol:
        filters += " AND symbol = ?"
        args.append(symbol.strip().upper())
    return page(db, filters, args, limit, offset)


def errors(db, owner, dates, module, limit, offset):
    filters, args = where(owner, dates, module)
    return page(db, filters + " AND status IN ('error','rejected')", args, limit, offset)


def durations(db, owner, dates, module):
    filters, args = where(owner, dates, module)
    return [dict(row) for row in db.execute(f"""SELECT module, action, COUNT(*) AS events,
        ROUND(AVG(duration_ms),3) AS mean_ms, MAX(duration_ms) AS max_ms FROM activity
        WHERE {filters} GROUP BY module, action ORDER BY module, action""", args)]


def linked_ids(session, owner, analysis_id):
    candidate = session.scalar(select(Analysis.candidate_id).join(Job, Job.analysis_id == Analysis.analysis_id)
                               .where(Analysis.analysis_id == analysis_id, Job.created_by_user_id == owner))
    if not candidate:
        return []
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


def usage(db, owner, dates):
    filters, args = where(owner, dates)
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


def timeline(db, owner, links, limit, offset):
    return page(db, "owner = ? AND correlation_id IN (SELECT value FROM json_each(?))",
                [owner, json.dumps(links)], limit, offset, chronological=True)


def features_for_owner(db, owner):
    return db.execute("SELECT analysis_id, dimension, name FROM analysis_features WHERE owner=?", (owner,))
