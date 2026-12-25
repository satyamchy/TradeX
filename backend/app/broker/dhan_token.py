"""Backward-compatible helpers. The account manager owns every scheduled rotation."""
import asyncio
from datetime import datetime
from app.dhan.auth import LEAD, expiry, maintain_linked
from app.trading.nse_session import now_ist, IST


def token_expiry(access_token: str) -> datetime | None:
    return expiry(access_token)


def refresh_due(access_token: str, refreshed_at: str | None, now: datetime | None = None) -> bool:
    moment = now or now_ist()
    if not moment.tzinfo:
        moment = moment.replace(tzinfo=IST)
    end = expiry(access_token)
    return bool(end and end - LEAD <= moment < end)


def parse_renewed_token(payload: object) -> str:
    """Pull the new access token out of a RenewToken body."""
    if isinstance(payload, str) and payload.strip():
        return payload.strip()
    if not isinstance(payload, dict):
        return ""
    for key in ("accessToken", "access_token", "token"):
        value = payload.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    data = payload.get("data")
    return parse_renewed_token(data)


async def refresh_saved_tokens_now() -> None:
    await asyncio.to_thread(maintain_linked)


refresh_saved_tokens = refresh_saved_tokens_now
