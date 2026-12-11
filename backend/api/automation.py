"""Compatibility imports. The implementation lives in app.api.automation."""

from app.api.automation import (
    router,
    EnableAutomationRequest,
    AutomationSettingsPatch,
    get_automation_status,
    enable_automation,
    disable_automation,
    square_off_open_positions,
    get_recent_cycles,
    get_automation_settings,
    patch_automation_settings,
)

__all__ = [
    "router",
    "EnableAutomationRequest",
    "AutomationSettingsPatch",
    "get_automation_status",
    "enable_automation",
    "disable_automation",
    "square_off_open_positions",
    "get_recent_cycles",
    "get_automation_settings",
    "patch_automation_settings",
]
