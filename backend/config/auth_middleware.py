import asyncio
import os
import time
import jwt
from sqlalchemy import select
from fastapi import HTTPException, Request
from starlette.responses import JSONResponse
from config.settings import cookie, origins
from config.permissions import LOGIN, authorize
from models.accounts import Session, User
from modules.M6_activity import events


def identity(factory, token, path):
    try:
        claims = jwt.decode(token or "", os.environ["JWT_SECRET"], algorithms=["HS256"],
                            options={"require":["exp","jti","sub"]})
    except jwt.InvalidTokenError:
        raise HTTPException(401, "Sign in required") from None
    with factory() as db:
        user = db.scalar(select(User).join(Session,Session.user_id==User.id).where(
            Session.id==claims["jti"], Session.expires>int(time.time()), User.id==claims["sub"], User.active))
        if not user:
            raise HTTPException(401, "Session expired")
        return user, claims["jti"], authorize(db, user, path)


async def guard(request: Request, call_next):
    path = request.url.path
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
    if target is None:
        return await call_next(request)
    desk = request.state.desk = await state.desks.get(target)
    token = events.install(desk.activity)
    try:
        with events.scope(owner=desk.paper.owner_id):
            return await call_next(request)
    finally:
        events.restore(token)
