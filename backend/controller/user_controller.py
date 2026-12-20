from uuid import uuid4
from fastapi import Request, HTTPException
from sqlalchemy import select, delete
from sqlalchemy.exc import IntegrityError
from app.shared.security import hash_password
from controller.auth_controller import public
from schemas.accounts import Create, Details
from models.accounts import User, Session


def users(request: Request):
    with request.app.state.db() as db:
        return {"rows":[public(u) for u in db.scalars(select(User).order_by(User.username))]}


def save(request, body, uid=None):
    if uid == request.state.user.id:
        raise HTTPException(400,"Cannot edit your own access")
    try:
        with request.app.state.db.begin() as db:
            if uid:
                user = db.get(User,uid,with_for_update=True)
                if not user:
                    raise HTTPException(404)
                db.execute(delete(Session).filter_by(user_id=uid))
            else:
                user = User(id=uuid4().hex,password_hash=hash_password(body.password))
                db.add(user)
            if body.dashboard_id:
                target = db.get(User,body.dashboard_id)
                if (body.role != "VIEWER" or not target or target.id == uid
                        or target.role == "VIEWER" or not target.active):
                    raise HTTPException(400,"Invalid dashboard grant")
            user.username, user.email = body.username.lower(), body.email.lower()
            user.role, user.active, user.dashboard_id = body.role, body.active, body.dashboard_id
            db.flush()
            return public(user)
    except IntegrityError:
        raise HTTPException(409,"Username or email already used") from None


def create(body: Create, request: Request):
    return save(request,body)


async def update(uid: str, body: Details, request: Request):
    result = save(request,body,uid)
    if not body.active or body.role=="VIEWER":
        await request.app.state.desks.stop(uid)
    return result
