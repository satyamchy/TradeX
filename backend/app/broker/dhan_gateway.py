"""Compatibility alias for the Module 4 dhan_gateway implementation."""

import sys

from modules.M4_execution.gateways import dhan_gateway

sys.modules[__name__] = dhan_gateway
