from modules.M4_execution.gateways.desk_broker import DhanBroker
from models import broker_account
from modules.M4_execution.gateways.dhan_auth import metadata


def save_credentials(factory, uid, client, token, web=False):
    broker_account.save_credentials(factory, uid, client, token, metadata(token, web))


def connect(factory, uid, body):
    try:
        broker = DhanBroker(body.client, body.token)
        funds = broker.read("get_fund_limits")
        if str(funds.get("dhanClientId")) != body.client:
            raise ValueError
    except Exception:
        raise PermissionError("Could not verify Dhan credentials") from None
    save_credentials(factory, uid, body.client, body.token, body.web)
