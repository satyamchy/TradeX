# 6. Dhan and dashboard

[Testing guide](../dhan-test.md) / [Data dictionary](../database.md)

Use Settings to connect the account you own. The broker adapter reads funds, orders, positions, holdings, trades, historical bars and quotes. The app has no live order submission route. Keep the token private even though the application only reads broker data.

**Dashboard** displays synthetic and NSE paper equity, session realised P&L and open P&L separately from Dhan funds, positions and the latest orders. **Funds** shows available balance, used margin and sync time. **Orders** lists broker orders. **Trades** lists executed trades. **Positions** shows current positions. **Holdings** shows the holding book. Both of the last two pages also provide simulated Guardian controls. Always compare the read-only broker table with Dhan.

The header shows paper mode, session state, streaming status and broker connection status separately. Streaming means the browser is receiving desk snapshots. It does not guarantee tick-level Dhan data or an open exchange. The backend normally refreshes connected broker books every 15 seconds and retries an offline account after 60 seconds. Missing data must not be interpreted as zero balance. A stale or unavailable notice means to wait for a new sync before comparing.

Trace backend/controller/broker_controller.py, app/desk/broker.py, app/desk/main.py refresh, controller/trading_controller.py and frontend/src/hooks/useDesk.ts. The authenticated WebSocket is /api/v1/events. HTTP /api/v1/snapshot provides fallback data. Books are refreshed in memory. Only encrypted credentials and their fingerprints persist in user_broker_accounts.
