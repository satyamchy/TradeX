import os
from pathlib import Path
from dotenv import load_dotenv
from cryptography.fernet import Fernet

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
origins = os.getenv("TRUSTED_ORIGINS", "http://localhost:5173,http://localhost:8000,http://127.0.0.1:8000").split(",")
hosts = os.getenv("TRUSTED_HOSTS", "localhost,127.0.0.1").split(",")


def validate():
    if len(os.environ["JWT_SECRET"].encode()) < 32:
        raise RuntimeError("Set a random JWT_SECRET of at least 32 bytes")
    Fernet(os.environ["CREDENTIALS_KEY"].encode())
    if "*" in origins or "*" in hosts:
        raise RuntimeError("Configure exact trusted hosts and origins")
    if os.getenv("APP_ENV","").strip().lower() == "production" and (
        not all(o.startswith("https://") for o in origins) or not secure()
    ):
        raise RuntimeError("Production requires HTTPS origins and secure cookies")


def secure():
    return os.getenv("COOKIE_SECURE", "true").lower() != "false"


def cookie():
    return "__Host-tradex" if secure() else "tradex"
