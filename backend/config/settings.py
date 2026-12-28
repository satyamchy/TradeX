from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict
import os
from pathlib import Path
from dotenv import load_dotenv
from cryptography.fernet import Fernet

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
LOCAL_ORIGINS = (
    "http://localhost:5173", "http://127.0.0.1:5173",
    "http://localhost:8000", "http://127.0.0.1:8000",
)


def trusted_origins():
    configured = os.getenv("TRUSTED_ORIGINS", ",".join(LOCAL_ORIGINS))
    return [origin.strip().rstrip("/") for origin in configured.split(",")]


origins = trusted_origins()


def trusted_hosts():
    configured = os.getenv("TRUSTED_HOSTS", "localhost,127.0.0.1")
    names = [name.strip().lower() for name in configured.split(",") if name.strip()]
    render_host = os.getenv("RENDER_EXTERNAL_HOSTNAME", "").strip().lower()
    if render_host:
        names.extend([render_host, "localhost", "127.0.0.1"])
    if not names or any("*" in name for name in names):
        raise RuntimeError("Configure exact trusted hosts")
    return list(dict.fromkeys(names))


hosts = trusted_hosts()


def validate():
    if len(os.environ["JWT_SECRET"].encode()) < 32:
        raise RuntimeError("Set a random JWT_SECRET of at least 32 bytes")
    Fernet(os.environ["CREDENTIALS_KEY"].encode())
    if "*" in origins:
        raise RuntimeError("Configure exact trusted hosts and origins")
    if os.getenv("APP_ENV","").strip().lower() == "production" and (
        not os.getenv("TRUSTED_ORIGINS")
        or not all(o.startswith("https://") or o in LOCAL_ORIGINS for o in origins)
        or not secure()
    ):
        raise RuntimeError("Production requires HTTPS for remote origins and secure cookies")


def secure():
    return os.getenv("COOKIE_SECURE", "true").lower() != "false"


def cookie():
    return "__Host-tradex" if secure() else "tradex"


class Settings(BaseSettings):
    """Environment-backed settings. Unknown environment keys are ignored."""

    app_name: str = "TradeX"
    app_env: str = "development"
    app_debug: bool = True
    api_version_prefix: str = "/api/v1"

    dhan_client_id: str = ""
    dhan_access_token: str = ""

    session_secret: str = "dev-session-secret-change-me"
    credentials_key: str = ""
    admin_username: str = "admin"
    admin_password: str = ""
    database_path: str = "tradex.db"
    instrument_master_path: str = "data/instruments/nse_equity.csv"
    frontend_origin: str = "http://localhost:5173"
    groq_api_key: str = ""
    groq_model: str = "llama-3.3-70b-versatile"
    analysis_quick_provider: str = "groq"
    analysis_quick_model: str = ""
    analysis_deep_provider: str = "groq"
    analysis_deep_model: str = ""
    tradingagents_data_dir: str = "data/tradingagents"

    trading_mode: str = "paper"
    live_trading_enabled: bool = False
    legacy_paper_automation: bool = False
    paper_starting_balance_inr: float = 100_000.0
    paper_ledger_path: str = "paper_ledger.json"
    paper_ledger_dir: str = "paper_ledgers"

    max_positions: int = 4
    capital_per_trade_pct: float = 0.20
    cash_reserve_pct: float = 0.10
    take_profit_pct: float = 1.5
    stop_loss_pct: float = 1.0
    max_daily_loss_inr: float = 2_000.0
    cycle_interval_seconds: int = 180
    screener_limit: int = 6

    backend_host: str = "0.0.0.0"
    backend_port: int = 8000

    model_config = SettingsConfigDict(
        env_file=None,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def live_execution_allowed(self) -> bool:
        """Live execution requires both mode selection and the explicit safety gate."""
        return (
            self.app_env.strip().lower() == "production"
            and self.trading_mode.strip().lower() == "live"
            and self.live_trading_enabled
        )

    def validate_runtime(self) -> None:
        """Fail closed on invalid production settings before the app starts."""
        if self.legacy_paper_automation and (self.trading_mode.strip().lower() != "paper" or self.live_trading_enabled):
            raise RuntimeError("Legacy automation requires paper mode and disabled live execution")
        if self.app_env.strip().lower() != "production":
            return
        if self.session_secret == "dev-session-secret-change-me" or len(self.session_secret) < 16:
            raise RuntimeError("Set a long SESSION_SECRET before APP_ENV=production")
        if not self.credentials_key:
            raise RuntimeError("Set CREDENTIALS_KEY before APP_ENV=production")
        if self.app_debug:
            raise RuntimeError("Set APP_DEBUG=false before APP_ENV=production")


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide settings object."""
    return Settings()


settings = get_settings()


def live_ready() -> bool:
    return os.getenv("DHAN_LIVE_READY") == "true"


def process_credentials() -> tuple[str | None, str | None]:
    return os.getenv("DHAN_CLIENT_ID"), os.getenv("DHAN_ACCESS_TOKEN")

def guardian_costs() -> tuple[list[str], str]:
    rates = [os.getenv("GUARDIAN_" + key + "_BPS", default)
             for key, default in (("BROKERAGE", "3"), ("TAX", "10"), ("CHARGES", "2"))]
    return rates, os.getenv("GUARDIAN_FIXED_INR", "0")


def chart_cache_limits() -> tuple[int, int]:
    return (max(0, int(os.getenv("CHART_CACHE_MINUTES", "60"))) * 60,
            max(0, int(os.getenv("CHART_CACHE_SYMBOLS", "500"))))


def activity_retention_days() -> int:
    return int(os.getenv("ACTIVITY_RETENTION_DAYS", "90"))


def bootstrap_broker(username: str) -> dict | None:
    if os.getenv("DHAN_OWNER_USERNAME") != username:
        return None
    client, token = process_credentials()
    return dict(client=client, token=token, web=os.getenv("DHAN_WEB_TOKEN") == "true")


def dhan_authorized_date() -> str | None:
    return os.getenv("DHAN_M4_AUTHORIZED_DATE")


def dhan_totp_enabled(client: str) -> bool:
    return (os.getenv("DHAN_ALLOW_TOTP") == "true" and client == os.getenv("DHAN_CLIENT_ID")
            and bool(os.getenv("DHAN_PIN") and os.getenv("DHAN_TOTP_SECRET")))


def encryption_key() -> str:
    return os.getenv("CREDENTIALS_KEY") or settings.credentials_key
