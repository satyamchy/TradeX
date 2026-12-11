"""Build exit thresholds from the approved entry and its trading session."""

from datetime import datetime

from modules.contracts import ApprovedOrderIntent
from modules.M3_decision_engine.schemas import StrategyPolicy
from modules.M5_position_monitoring.schemas import MonitorRules
from app.trading.nse_session import IST, SQUARE_OFF


def monitor_rules(intent: ApprovedOrderIntent, policy: StrategyPolicy, submitted_at: datetime) -> MonitorRules:

    square_off = submitted_at.astimezone(IST).replace(
        hour=SQUARE_OFF.hour,
        minute=SQUARE_OFF.minute,
        second=0,
        microsecond=0,
    )
    return MonitorRules(
        version=f"{policy.key}:{policy.version}",
        stop_loss_price=intent.stop_loss,
        target_price=intent.target,
        square_off_at=square_off,
        max_market_age_seconds=policy.max_market_age_seconds,
    )
