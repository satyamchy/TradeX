"""Compatibility alias for the Module 4 trading_gateway implementation."""

import sys

from modules.M4_execution.gateways import trading_gateway

sys.modules[__name__] = trading_gateway
