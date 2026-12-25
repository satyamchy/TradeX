"""This user's funds, positions, and orders. Live mode uses their Dhan token."""

from fastapi import HTTPException, Request

from models import pipeline_account as db
from config.auth import current_user, require_trader
from utils.encryption import encrypt_secret
from modules.M4_execution.gateways.dhan_gateway import CredentialsRequired, DhanRequestError
from modules.M4_execution.gateways.paper_ledger import PaperLedgerError
from modules.M4_execution.gateways.trading_gateway import gateway_for_user


from schemas.dhan_schema import DhanCredentialsRequest


async def get_funds(request: Request):
    """Cash available for a new reserve, in INR. 401 when logged out. 502 when Dhan fails."""
    user = current_user(request)
    try:
        balance = await gateway_for_user(user).get_available_balance_inr()
    except CredentialsRequired as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except (DhanRequestError, PaperLedgerError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return {"mode": gateway_for_user(user).mode, "available_balance_inr": round(balance, 2)}


async def get_positions(request: Request):
    """Open positions for this user. Quantity is signed shares. 401 when logged out."""
    user = current_user(request)
    try:
        positions = await gateway_for_user(user).get_open_positions()
    except CredentialsRequired as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except (DhanRequestError, PaperLedgerError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return {"mode": gateway_for_user(user).mode, "count": len(positions), "positions": positions}


async def get_orders(request: Request):
    """This user's live orders, or their paper fills. 401 when logged out."""
    user = current_user(request)
    try:
        orders = await gateway_for_user(user).get_orders()
    except CredentialsRequired as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except (DhanRequestError, PaperLedgerError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return {"mode": gateway_for_user(user).mode, "count": len(orders), "orders": orders}


def put_dhan_credentials(body: DhanCredentialsRequest, request: Request):
    """Save this trader's Dhan client id and access token.

    403 unless the caller is a trader. 400 when CREDENTIALS_KEY is missing.
    The response says only that they were saved.
    """
    user = require_trader(request)
    db.save_dhan_credentials(
        user["id"],
        encrypt_secret(body.client_id.strip()),
        encrypt_secret(body.access_token.strip()),
    )
    db.add_event(user["id"], "dhan_credentials", "placed", detail="credentials saved")
    return {"dhan_saved": True}
