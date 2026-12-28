import re
from typing import Any
from time import perf_counter
from uuid import uuid4
from config.logger import bind_log_context, reset_log_context
from modules.M6_activity.workspace import REQUEST_MODULES, record_request
import asyncio
from fastapi import HTTPException, Request
from starlette.responses import JSONResponse
from config.settings import cookie, origins
from config.permissions import LOGIN, SELF
from modules.M6_activity import events


from config.auth import identity


async def guard(request: Request, call_next):
    path = request.url.path
    desks = getattr(request.app.state, "desks", None)
    if desks and desks.failed and path in ("/", "/scanner"):
        return JSONResponse({"detail": "Desk startup failed"}, 503)
    if not path.startswith("/api/"):
        return await call_next(request)
    if request.method not in ("GET","HEAD","OPTIONS") and (
        request.headers.get("origin") not in origins or request.headers.get("x-tradex") != "local"
    ):
        return JSONResponse({"detail":"Untrusted request"}, 403)
    if path == LOGIN:
        return await call_next(request)
    state = request.app.state
    try:
        user, sid, target = await asyncio.to_thread(identity,state.db, request.cookies.get(cookie()), path)
    except HTTPException as exc:
        return JSONResponse({"detail":exc.detail}, exc.status_code)
    request.state.user, request.state.sid = user, sid
    if not state.desks.ready and path not in SELF:
        return JSONResponse({"detail": "Desk handoff in progress"}, 503, headers={"Retry-After": "2"})
    if target is None:
        return await call_next(request)
    desk = request.state.desk = await state.desks.get(target)
    token = events.install(desk.activity)
    try:
        with events.scope(owner=desk.paper.owner_id):
            return await call_next(request)
    finally:
        events.restore(token)


async def invalid(request, exc):
    return JSONResponse({"detail":[{"loc":e["loc"],"msg":e["msg"]} for e in exc.errors()]},422)


async def audit(request, call_next):
    started = perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        response.headers["Cache-Control"] = "no-store"
        return response
    finally:
        desk = getattr(request.state, "desk", None)
        if desk is not None and request.url.path in REQUEST_MODULES:
            await asyncio.to_thread(record_request, desk, request.url.path, status, started)


async def request_context(request: Request, call_next: Any):
    supplied = request.headers.get("X-Request-ID", "")
    request_id = supplied if re.fullmatch(r"[A-Za-z0-9._-]{1,128}", supplied) else str(uuid4())
    activity_token = events.install(getattr(request.app.state, "activity_store", None))
    tokens = bind_log_context(request_id=request_id)
    try:
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response
    finally:
        events.restore(activity_token)
        reset_log_context(tokens)

