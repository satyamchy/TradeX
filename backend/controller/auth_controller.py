import os
import time
from threading import Lock
from typing import Literal
from uuid import uuid4
import jwt
from sqlalchemy import select, delete, or_
from fastapi import Request, Response, HTTPException
from config.settings import secure, cookie
from pydantic import BaseModel, StrictBool, ConfigDict
from models.accounts import Session, User, CONTROL_FIELDS
from schemas.accounts import Login, Change
from app.shared.security import hash_password, password_matches

lock = Lock()
attempts = {}
dummy = hash_password(uuid4().hex)


def limit(ip, name):
    now = time.monotonic()
    with lock:
        for key in list(attempts):
            if attempts[key][0] <= now:
                del attempts[key]
        for key, maximum in ((("ip",ip),30),(("login",name),6)):
            entry = attempts.setdefault(key,[now+300,0])
            if entry[1] >= maximum:
                raise HTTPException(429, "Too many attempts. Try again in five minutes")
            entry[1] += 1


def public(user):
    return {k:getattr(user,k) for k in ("id","username","email","active","role","dashboard_id")}


def login(body: Login, request: Request, response: Response):
    name = body.login.strip().lower()
    limit(request.client.host, name)
    factory = request.app.state.db
    with factory() as db:
        user = db.scalar(select(User).where(or_(User.username==name, User.email==name)))
        digest = user.password_hash if user else dummy
    if len(body.password.encode()) > 72 or not password_matches(body.password,digest) or not user or not user.active:
        raise HTTPException(401, "Invalid login")
    with lock:
        attempts.pop(("login",name),None)
    sid, expires = uuid4().hex, int(time.time())+86400
    with factory.begin() as db:
        fresh = db.get(User,user.id,with_for_update=True)
        if not fresh.active or fresh.password_hash != digest:
            raise HTTPException(401, "Invalid login")
        db.execute(delete(Session).where(Session.expires <= int(time.time())))
        db.add(Session(id=sid,user_id=user.id,expires=expires))
    token = jwt.encode(dict(sub=user.id,jti=sid,exp=expires),os.environ["JWT_SECRET"],algorithm="HS256")
    response.set_cookie(cookie(),token,max_age=86400,httponly=True,secure=secure(),
                        samesite="none" if secure() else "lax")
    return public(fresh)


class Controls(BaseModel):
    model_config = ConfigDict(extra="forbid")
    field: Literal["trading","ai_analysis","buying","selling"]
    enabled: StrictBool


def me(request: Request):
    user = request.state.user
    return {**public(user), "controls": {key: getattr(user,key) for key in CONTROL_FIELDS}}


async def controls(body: Controls, request: Request):
    desks = request.app.state.desks
    uid = request.state.user.id
    async with desks.lock:
        with request.app.state.db.begin() as db:
            user = db.get(User, uid, with_for_update=True)
            if not user or not user.active or user.role not in ("OWNER", "TRADER"):
                raise HTTPException(403)
            setattr(user, body.field, body.enabled)
            values = {key: getattr(user,key) for key in CONTROL_FIELDS}
        if uid in desks.items:
            desks.items[uid].paper.controls = values
    return values


def logout(request: Request, response: Response):
    with request.app.state.db.begin() as db:
        db.execute(delete(Session).filter_by(id=request.state.sid))
    response.delete_cookie(cookie(),secure=secure(),httponly=True,samesite="none" if secure() else "lax")
    return {"ok":True}


def password(body: Change, request: Request, response: Response):
    user = request.state.user
    if len(body.current.encode()) > 72 or not password_matches(body.current,user.password_hash):
        raise HTTPException(400,"Incorrect current password")
    digest = hash_password(body.password)
    with request.app.state.db.begin() as db:
        fresh = db.get(User,user.id,with_for_update=True)
        if fresh.password_hash != user.password_hash:
            raise HTTPException(401)
        fresh.password_hash = digest
        db.execute(delete(Session).filter_by(user_id=user.id))
    return logout(request,response)
