import asyncio
from config.settings import bootstrap_broker
from fastapi import HTTPException, Request
from sqlalchemy.exc import IntegrityError
from modules.M4_execution import connection as broker_service
from schemas.auth_schema import Credentials


async def connect_environment(request: Request):
    # Only the explicitly assigned workspace owner may bind process credentials.
    user = request.state.user
    credentials = bootstrap_broker(user.username) if user.role == "OWNER" else None
    if credentials is None:
        raise HTTPException(403, "Environment account not assigned to this owner")
    try:
        body = Credentials(**credentials)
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
