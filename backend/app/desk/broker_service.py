from .broker import DhanBroker
from .broker_repository import save_credentials


def connect(factory, uid, body):
    try:
        broker = DhanBroker(body.client, body.token)
        funds = broker.read("get_fund_limits")
        if str(funds.get("dhanClientId")) != body.client:
            raise ValueError
    except Exception:
        raise PermissionError("Could not verify Dhan credentials") from None
    save_credentials(factory, uid, body.client, body.token, body.web)
