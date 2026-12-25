"""One owner per API account under TradeX's single_worker guard."""
import asyncio
import base64
import hashlib
import hmac
from http.client import HTTPSConnection
import json
import os
from threading import RLock
from datetime import datetime, timedelta
from urllib.parse import urlencode, urlsplit

from app.shared.security import encrypt_secret, decrypt_secret
from app.trading.nse_session import now_ist, IST
from models.accounts import User, UserSettings
from .service import check, operations, Denied

LEAD = timedelta(hours=2)
_accounts = {}
_lock = RLock()


def expiry(token, reported=None):
    """An unverified exp is a clock hint only. Identity is verified separately."""
    try:
        part = token.split(".")[1]
        exp = json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))["exp"]
        return datetime.fromtimestamp(int(exp), IST)
    except (ValueError, TypeError, KeyError, IndexError, OverflowError, OSError):
        if reported:
            stamp = datetime.fromisoformat(reported)
            if stamp.tzinfo:
                return stamp.astimezone(IST)
    return None


def generation_enabled(client):
    return (os.getenv("DHAN_ALLOW_TOTP") == "true" and client == os.getenv("DHAN_CLIENT_ID")
            and bool(os.getenv("DHAN_PIN") and os.getenv("DHAN_TOTP_SECRET")))


def totp(secret, timestamp):
    # Standard authenticator profile, 30-second counter and six digits.
    value = secret.replace(" ", "").upper().rstrip("=")
    key = base64.b32decode(value + "=" * (-len(value) % 8))
    counter = (int(timestamp) // 30).to_bytes(8, "big")
    digest = hmac.digest(key, counter, "sha1")
    start = digest[-1] & 15
    return f"{(int.from_bytes(digest[start:start+4], 'big') & 0x7fffffff) % 1000000:06}"


def rotate(client, token, generate=False):
    """Avoid request logging, proxies and redirects on the PIN-bearing endpoint."""
    op = operations["generateAccessToken" if generate else "renewToken"]
    url = urlsplit(op["url"])
    path = url.path
    headers = {"Accept": "application/json"}
    if generate:
        if not generation_enabled(client):
            raise Denied("Interactive verification required")
        path += "?" + urlencode(dict(dhanClientId=client, pin=os.environ["DHAN_PIN"],
            totp=totp(os.environ["DHAN_TOTP_SECRET"], now_ist().timestamp())))
    else:
        headers.update({"access-token": token, "dhanClientId": client})
    conn = HTTPSConnection(url.hostname, timeout=15)
    try:
        conn.request(op["method"], path, headers=headers)
        response = conn.getresponse()
        data = json.loads(response.read())
        check(data, response.status)
        return data
    finally:
        conn.close()


def fingerprint(value):
    return hashlib.sha256(value.encode()).hexdigest()


def metadata(token, web):
    end = expiry(token)
    return dict(web=web, expires=end.isoformat() if end else None, lastRenewal=None, error=None)


def write_session(row, token, meta):
    row.token_hash = fingerprint(token)
    row.token = encrypt_secret(token)
    row.preferences = {**(row.preferences or {}), "dhan_session": encrypt_secret(json.dumps(meta))}


def current_pair(client, token, *, trading=False):
    """Only substitute for a known credential version, never by client ID alone."""
    with _lock:
        account = _accounts.get(client)
    if account:
        if fingerprint(token or "") not in account.versions:
            raise Denied("Credential version does not match the linked account")
        return account.pair(trading=trading)
    if trading:
        raise Denied("Live execution requires a linked, authorized Dhan session")
    return client, token


class Account:
    def __init__(self, factory, uid, client, token, meta):
        self.factory, self.uid, self.client = factory, uid, client
        self.token, self.meta = token, meta
        self.versions = {fingerprint(token)}
        if meta.get("bootstrap"):
            self.versions.add(meta["bootstrap"])
        self.lock = RLock()
        self.closed = False
        self.blocked = False

    @classmethod
    def load(cls, factory, uid):
        with factory() as db:
            row = db.get(UserSettings, uid)
            if not row or not row.client or not row.token:
                return None
            client, token = decrypt_secret(row.client), decrypt_secret(row.token)
            saved = row.preferences.get("dhan_session")
            # Existing links have no reliable record of the token issuer.
            meta = json.loads(decrypt_secret(saved)) if saved else metadata(token, False)
        obj = cls(factory, uid, client, token, meta)
        with _lock:
            _accounts[client] = obj
        return obj

    def close(self):
        with self.lock, _lock:
            self.closed = True
            if _accounts.get(self.client) is self:
                del _accounts[self.client]

    def status(self):
        meta = self.meta
        end = datetime.fromisoformat(meta["expires"]) if meta["expires"] else None
        state = ("Failed" if meta["error"] else "Unknown expiry" if not end else
                 "Expired" if end <= now_ist() else "Active")
        return dict(status=state, **{k:meta.get(k) for k in ("expires","web","lastRenewal","error")})

    def pair(self, *, trading=False):
        with self.lock:
            if (self.closed or self.blocked or self.meta["error"] or self.status()["status"] == "Expired"
                    or (trading and self.status()["status"] != "Active")):
                raise Denied("Dhan authorization unavailable. Verify credentials in Settings.")
            return self.client, self.token

    def delay(self, now):
        if self.closed or self.blocked or self.meta["error"] or not self.meta["expires"]:
            return None
        end = datetime.fromisoformat(self.meta["expires"])
        if self.meta["web"]:
            return max(0, (end - LEAD - now).total_seconds())
        if generation_enabled(self.client):
            return max(0, (end - now).total_seconds())
        return None

    def maintain(self):
        with self.lock:
            now = now_ist()
            if self.delay(now) != 0:
                return
            generate = now >= datetime.fromisoformat(self.meta["expires"])
            try:
                with self.factory.begin() as db:
                    row = db.get(UserSettings, self.uid, with_for_update=True)
                    user = db.get(User, self.uid)
                    if (not user or not user.active or user.role == "VIEWER" or not row
                            or row.token_hash != fingerprint(self.token)):
                        self.blocked = True
                        return
                    try:
                        response = rotate(self.client, self.token, generate)
                        token = response["accessToken"]
                        end = expiry(token, response.get("expiryTime"))
                        if (str(response["dhanClientId"]) != self.client or not isinstance(token, str)
                                or not token or token == self.token or not end or end <= now + LEAD):
                            raise ValueError("Invalid renewal")
                        meta = dict(self.meta, web=not generate, expires=end.isoformat(),
                                    lastRenewal=now.isoformat(timespec="seconds"), error=None)
                    except Exception:
                        token = self.token
                        meta = dict(self.meta, error="Dhan verification required. Live orders blocked.")
                    write_session(row, token, meta)
                self.token, self.meta = token, meta
                self.versions.add(fingerprint(token))
            except Exception:
                self.blocked = True
                self.meta = dict(self.meta, error="Cannot save Dhan session. Live orders blocked.")

    async def schedule(self):
        while (delay := self.delay(now_ist())) is not None:
            if delay:
                await asyncio.sleep(delay)
            await asyncio.to_thread(self.maintain)


def maintain_linked():
    """Compatibility hook for callers that used the legacy credential loop."""
    with _lock:
        linked = list(_accounts.values())
    for account in linked:
        account.maintain()
