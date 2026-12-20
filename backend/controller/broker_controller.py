import asyncio
from hashlib import sha256
from fastapi import HTTPException, Request
from sqlalchemy.exc import IntegrityError
from app.desk.broker import DhanBroker
from app.shared.security import encrypt_secret
from models.accounts import Broker
from schemas.accounts import Credentials


async def connect(body: Credentials, request: Request):
    uid = request.state.user.id
    try:
        broker = DhanBroker(body.client,body.token)
        funds = await asyncio.to_thread(broker.read,"get_fund_limits")
        if str(funds.get("dhanClientId")) != body.client:
            raise ValueError
    except Exception:
        raise HTTPException(400,"Could not verify Dhan credentials") from None
    try:
        with request.app.state.db.begin() as db:
            row = db.get(Broker,uid,with_for_update=True)
            fingerprint = sha256(body.client.encode()).hexdigest()
            if row and row.client_hash != fingerprint:
                raise HTTPException(409,"A different account is already linked")
            if not row:
                row = Broker(user_id=uid,client_hash=fingerprint,client=encrypt_secret(body.client))
                db.add(row)
            row.token_hash = sha256(body.token.encode()).hexdigest()
            row.token = encrypt_secret(body.token)
    except IntegrityError:
        raise HTTPException(409,"Account or token already registered") from None
    await request.app.state.desks.stop(uid)
    return {"ok":True}
