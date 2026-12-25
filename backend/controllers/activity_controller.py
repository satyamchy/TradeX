"""Authenticated, owner-scoped reads. All routes run in FastAPI's thread pool."""
from models import activity_report as queries

from contextlib import contextmanager
from datetime import timezone
import sqlite3
from typing import Literal
from uuid import UUID

from fastapi import Depends, HTTPException, Query, Request
from pydantic import AwareDatetime
from config.auth import current_user
from modules.M6_activity.events import STANDALONE_OWNER
from modules.M6_activity import reports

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


def activities(request: Request, owner: int = Depends(owner_id), dates: dict = Depends(window),
               module: Module | None = None, symbol: str | None = Query(None, max_length=32),
               limit: int = Query(100, ge=1, le=500), offset: int = Query(0, ge=0)):
    with reader(request) as db:
        return queries.activities(db, owner, dates, module, symbol, limit, offset)


def errors(request: Request, owner: int = Depends(owner_id), dates: dict = Depends(window),
           module: Module | None = None, limit: int = Query(100, ge=1, le=500), offset: int = Query(0, ge=0)):
    with reader(request) as db:
        return queries.errors(db, owner, dates, module, limit, offset)


def durations(request: Request, owner: int = Depends(owner_id), dates: dict = Depends(window),
              module: Module | None = None):
    with reader(request) as db:
        return queries.durations(db, owner, dates, module)


def timeline(analysis_id: UUID, request: Request, owner: int = Depends(owner_id),
             view: Literal["activity", "records"] = "activity",
             limit: int = Query(200, ge=1, le=500), offset: int = Query(0, ge=0)):
    correlation = str(analysis_id)
    links = [correlation]
    if owner != STANDALONE_OWNER:
        with request.app.state.db_session_factory() as session:
            links = queries.linked_ids(session, owner, correlation)
            if not links:
                raise HTTPException(404, "Analysis not found")
            if view == "records":
                return {"correlation_id": correlation, "events": queries.persisted_events(
                    session, owner, correlation, links, limit, offset)}
    elif view == "records":
        raise HTTPException(422, "Standalone research uses the activity view")
    with reader(request) as db:
        # The seed exists before M2 allocates an analysis ID. A candidate can be
        # reused, so include its selection and never another analysis for it.
        rows = queries.timeline(db, owner, links, limit, offset)
    for event in rows:
        event["correlation_id"] = correlation
    return {"correlation_id": correlation, "events": rows}


def usage(request: Request, owner: int = Depends(owner_id), dates: dict = Depends(window)):
    with reader(request) as db:
        return queries.usage(db, owner, dates)


def performance(request: Request, owner: int = Depends(owner_id),
                mode: Literal["PAPER", "LIVE"] = "PAPER", min_samples: int = Query(3, ge=1, le=10000)):
    state = request.app.state
    return reports.performance(state.activity_store, state.db_session_factory, owner, mode, min_samples)


def health(request: Request, owner: int = Depends(owner_id)):
    store = request.app.state.activity_store
    return {"writer_ready": bool(store and store.ready.is_set() and store.thread.is_alive()),
            "dropped_events_process_total": store.dropped if store else None,
            "retention_days": 90}
