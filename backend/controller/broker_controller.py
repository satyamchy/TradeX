import asyncio
import os
from fastapi import HTTPException, Request
from sqlalchemy.exc import IntegrityError
from app.desk import broker_service
from schemas.accounts import Credentials


async def connect_environment(request: Request):
    # Only the explicitly assigned workspace owner may bind process credentials.
    user = request.state.user
    if user.role != "OWNER" or os.getenv("DHAN_OWNER_USERNAME") != user.username:
        raise HTTPException(403, "Environment account not assigned to this owner")
    try:
        body = Credentials(client=os.getenv("DHAN_CLIENT_ID"),token=os.getenv("DHAN_ACCESS_TOKEN"),
                           web=os.getenv("DHAN_WEB_TOKEN")=="true")
    except ValueError:
        raise HTTPException(400, "Check server-side Dhan credentials") from None
    return await connect(body,request)


async def connect(body: Credentials, request: Request):
    uid = request.state.user.id
    try:
        await asyncio.to_thread(broker_service.connect, request.app.state.db, uid, body)
    except PermissionError as exc:
        raise HTTPException(400, str(exc)) from None
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from None
    except IntegrityError:
        raise HTTPException(409, "Account or token already registered") from None
    await request.app.state.desks.stop(uid)
    await request.app.state.desks.get(request.state.user)
    return {"ok": True}
