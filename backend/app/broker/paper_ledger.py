"""Compatibility alias for the Module 4 paper_ledger implementation."""

import sys

from modules.M4_execution.gateways import paper_ledger

sys.modules[__name__] = paper_ledger
