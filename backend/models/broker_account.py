"""Store only encrypted credentials, using fingerprints to enforce account uniqueness."""

from config.settings import process_credentials
from hashlib import sha256
import json
from utils.encryption import encrypt_secret
from models.accounts import UserSettings


def fingerprint(value):
    return sha256(value.encode()).hexdigest()


def write_session(row, token, meta):
    row.token_hash = fingerprint(token)
    row.token = encrypt_secret(token)
    row.preferences = {**(row.preferences or {}), "dhan_session": encrypt_secret(json.dumps(meta))}


def save_credentials(factory, uid, client, token, meta):
    with factory.begin() as db:
        row = db.get(UserSettings, uid, with_for_update=True)
        fingerprint = sha256(client.encode()).hexdigest()
        if row.client_hash and row.client_hash != fingerprint:
            raise ValueError("A different account is already linked")
        row.client_hash = fingerprint
        row.client = encrypt_secret(client)
        if (client, token) == process_credentials():
            meta["bootstrap"] = sha256(token.encode()).hexdigest()
        write_session(row, token, meta)
