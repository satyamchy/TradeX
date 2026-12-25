from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException
from config.settings import encryption_key


def _fernet() -> Fernet:
    key = encryption_key()
    if not key:
        raise HTTPException(status_code=400, detail="CREDENTIALS_KEY is not set")
    try:
        return Fernet(key.encode())
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=500, detail="CREDENTIALS_KEY is not a valid Fernet key") from exc


def encrypt_secret(value: str) -> str:
    """Encrypt a Dhan client id or access token for storage."""
    return _fernet().encrypt(value.encode()).decode()


def decrypt_secret(value: str | None) -> str:
    """Decrypt stored credentials, returning an empty value when absent."""
    if not value:
        return ""
    try:
        return _fernet().decrypt(value.encode()).decode()
    except InvalidToken as exc:
        raise HTTPException(status_code=500, detail="Stored Dhan credentials could not be decrypted") from exc


