"""Store only encrypted credentials, using fingerprints to enforce account uniqueness."""

import os
from hashlib import sha256
from app.dhan.auth import metadata, write_session
from app.shared.security import encrypt_secret
from models.accounts import UserSettings


def save_credentials(factory, uid, client, token, web=False):
    with factory.begin() as db:
        row = db.get(UserSettings, uid, with_for_update=True)
        fingerprint = sha256(client.encode()).hexdigest()
        if row.client_hash and row.client_hash != fingerprint:
            raise ValueError("A different account is already linked")
        row.client_hash = fingerprint
        row.client = encrypt_secret(client)
        meta = metadata(token, web)
        if client == os.getenv("DHAN_CLIENT_ID") and token == os.getenv("DHAN_ACCESS_TOKEN"):
            meta["bootstrap"] = sha256(token.encode()).hexdigest()
        write_session(row, token, meta)
