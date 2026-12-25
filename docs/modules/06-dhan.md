# 6. Dhan and dashboard

[Testing guide](../dhan-test.md) / [Data dictionary](../database.md)

Use Settings to connect the account you own. The broker adapter reads funds, orders, positions, holdings, trades, historical bars and quotes. Keep the token private. Live execution is disabled by default. The separate command workflow requires deployment controls and explicit date-bound authorization. See the [Dhan reference](../../.codex/DHAN_API.md).

**Dashboard** displays synthetic and NSE paper equity, session realised P&L and open P&L separately from Dhan funds, positions and the latest orders. **Funds** shows available balance, used margin and sync time. **Orders** lists broker orders. **Trades** lists executed trades. **Positions** shows current positions. **Holdings** shows the holding book. Both of the last two pages also provide simulated Guardian controls. Always compare the read-only broker table with Dhan.

The header shows paper mode, session state, streaming status and broker connection status separately. Streaming means the browser is receiving desk snapshots. It does not guarantee tick-level Dhan data or an open exchange. Refresh Dhan books explicitly to request a new snapshot. Missing data must not be interpreted as zero balance. A stale or unavailable notice means to wait for a new sync before comparing.

Follow the connection through backend/routes/route_dhan.py and controllers/broker_controller.py. Book refresh goes through routes/route_trading.py and controllers/trading_controller.py to modules/M4_execution/gateways/desk_broker.py. The authenticated WebSocket is /api/v1/events. HTTP /api/v1/snapshot provides fallback data. The current book snapshot lives in memory. User settings store encrypted credentials and account metadata. The ledger records observed orders and fills.
