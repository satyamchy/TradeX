"""The TradingAgents graph with one extension: operator knowledge reaches every agent.

``resolve_instrument_context`` is a public hook upstream calls once at the start of each run;
its result becomes ``state["instrument_context"]``, which every agent prompt includes.
We subclass instead of editing ``vendor/``.
"""

from __future__ import annotations

import functools


@functools.cache
def graph_class():
    # Imported lazily: loading TradingAgents pulls in LangChain/LangGraph.
    from tradingagents.graph.trading_graph import TradingAgentsGraph

    class M2Graph(TradingAgentsGraph):
        def __init__(self, *args, knowledge_block: str | None = None, **kwargs):
            self._m2_knowledge_block = knowledge_block or ""
            super().__init__(*args, **kwargs)

        def resolve_instrument_context(self, ticker, asset_type="stock", trade_date=None):
            context = super().resolve_instrument_context(ticker, asset_type, trade_date)
            if self._m2_knowledge_block:
                context = f"{context}\n\n{self._m2_knowledge_block}"
            return context

    return M2Graph


def create_graph(**kwargs):
    """Default graph factory used by the service."""
    return graph_class()(**kwargs)
