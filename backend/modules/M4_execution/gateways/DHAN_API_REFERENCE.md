# TradeX DhanHQ API reference

## Scope and sources

TradeX pins `dhanhq==2.0.2`. The examples below describe that Python client and the local desk. Check [Dhan's API documentation](https://docs.dhanhq.co/api/v2/) and the [official Python SDK](https://github.com/dhan-oss/DhanHQ-py#readme) before upgrading. Current SDK examples use DhanContext and newer class names. Do not mix those constructors with 2.0.2.

The dashboard uses `app/desk/broker.py::DhanBroker` for read access. The legacy execution adapter is `modules/M4_execution/gateways/dhan_gateway.py`. The Guardian has no live order endpoint. The simulated limit ledger tracks Dhan holdings separately from the real books. An approval in the dashboard applies only to a paper exit.

## Account access

Keep `DHAN_CLIENT_ID` and `DHAN_ACCESS_TOKEN` in backend/.env. Restart after updating. The pinned constructor takes client ID and token. Never log the authorization header, client object, environment or raw broker errors. The HTTPS REST base is `https://api.dhan.co/v2`. The SDK supplies the access token and market data client ID.

- [Authentication](https://docs.dhanhq.co/api/v2/authentication) covers account access. The legacy `app/broker/dhan_token.py::renew_access_token` uses `/RenewToken` for an eligible, still valid token. The dashboard does not run the legacy renewal worker. Reauthenticate through Dhan when renewal is unavailable.
- `GET /api/v1/health` reports desk readiness and the broker status. `GET /api/v1/snapshot` exposes allowlisted account fields. The application is for single-user loopback use only.
- The dashboard polls after each read cycle, normally waiting 15 seconds on success and 60 seconds on failure. A missing book is unavailable. It must never be interpreted as zero outstanding orders.

## Reads and data

| Broker operation | Pinned SDK method and inputs | TradeX integration |
|---|---|---|
| [Funds and margin](https://docs.dhanhq.co/api/v2/funds/get-fund-limits) GET /fundlimit | get_fund_limits(), no body | DhanBroker.account returns available and utilized funds. Accepts both availableBalance and availabelBalance. |
| GET /holdings and /positions | get_holdings(), get_positions() | account, Guardian portfolio and snapshot. Keep securityId, exchange, product, totalQty, availableQty, netQty, avgCostPrice and costPrice distinct. |
| GET /orders and /trades | get_order_list(), get_trade_book() | Orders and Trades in snapshot. A trade is a fill. An order can have multiple fills. |
| GET /trades/{from}/{to}/{page} | get_trade_history(from_date, to_date, page_number) | purchase_history checks the first page of a recent 30-calendar-day window. Latest matching BUY is evidence of a fill only. Original acquisition date and tax lots may remain unknown. |
| POST /marketfeed/quote | quote_data with a segment mapped to numeric security IDs | portfolio_quotes and POST /api/v1/quotes. Quote access can require a data entitlement. An ALL holding needs a verified exchange mapping. |
| POST /charts/intraday | intraday_minute_data with security ID, segment, instrument type, dates and interval | history, POST /api/v1/market. The dashboard aggregates completed minutes locally. |
| POST /charts/historical | historical_daily_data with security ID, segment, instrument type, dates and optional expiry code | SDK only. No desk daily-history route. |

Illustrative quote input and abbreviated SDK result, using example values only

```json
{"NSE_EQ":[1333]}
```

```json
{"status":"success","data":{"data":{"NSE_EQ":{"1333":{"last_price":105.5,"volume":12500}}}}}
```

Normalize the data envelope before accessing segments. Never substitute a historical close for a current tradable quote. A stale, missing or unparseable trade timestamp blocks mirrored sales.

## Order management

[Order entry](https://docs.dhanhq.co/api/v2/orders/place-order) uses POST /orders. The pinned place_order method needs security_id, exchange_segment, transaction_type (BUY or SELL), quantity, order_type, product_type and price. Check tick, lot, product, trading hours, authorization, account permissions and current broker restrictions. A limit sell specifies a minimum execution price. It cannot guarantee a fill. A stop trigger alone cannot bound the fill price.

This partial example describes the wire fields only. No dashboard action sends it.

```json
{"securityId":"1333","exchangeSegment":"NSE_EQ","transactionType":"SELL","quantity":2,"orderType":"LIMIT","productType":"CNC","price":105.5,"validity":"DAY","correlationId":"example-only"}
```

Illustrative acknowledgment

```json
{"orderId":"example-01","orderStatus":"PENDING"}
```

| Operation | SDK and parameters | TradeX boundary |
|---|---|---|
| Buy or sell | place_order, unique tag for correlation | Legacy place_market_order and place_stop_order are separate from Guardian. Neither is a protected Guardian exit. |
| Change pending order | PUT /orders/{id}, modify_order(order_id, order_type, leg_name, quantity, price, trigger_price, disclosed_quantity, validity) | SDK only. Recheck remaining quantity and price protection before modifications. |
| Cancel | DELETE /orders/{id}, cancel_order(order_id) | Legacy cancel_order. Confirm final order status and any intervening fills. |
| Status | GET /orders/{id} or /orders/external/{correlationID}, get_order_by_id or get_order_by_correlationID | Legacy poll_order and find_order_by_tag. Unknown status blocks duplicate submission. |
| Conditional and target | The pinned Forever API exposes place_forever, get_forever, modify_forever and cancel_forever under /forever/orders. Include order_flag, trigger_Price and corresponding second-leg fields where applicable. | No account-side conditional order is created by Guardian. [Super Orders](https://docs.dhanhq.co/api/v2/super-orders/place-super-order) and newer conditional-order features require separate SDK compatibility and entitlement checks. |

The pinned OrderSocket connects to `wss://api-order-update.dhan.co` and DhanFeed supports market streaming. The [official SDK feed examples](https://github.com/dhan-oss/DhanHQ-py#readme) use newer classes. This desk uses REST reads and publishes snapshots on local `/api/v1/events` every two seconds. Local WebSocket frequency is independent of quote freshness.

Compare outstanding sells, confirmed traded quantity, latest trades and actual remaining positions before considering any retry. Working or partially filled sells block the entire instrument in the Guardian. It does not retry a real sell. Rejected, cancelled and expired orders can still have prior fills. A pending response is never a completed sale.

## Guardian and activity

- GET /api/v1/guardian returns long exposures, paper availability, rule state, analysis and pending approvals. GET /api/v1/guardian/history?position=... returns recent events. GET /api/v1/activity includes sanitized M5 events.
- POST /api/v1/guardian uses application/json and X-TradeX set to local. Use a fresh UUID per operation. An example analysis request is below.

```json
{"key":"f1143778-569d-4621-8be1-f0fd8300e420","action":"all"}
```

- Save settings with action save, current position ID and version, plus rules. Set interval to zero to disable scheduling. A nonzero interval is in minutes. A local Ollama model can be selected with GUARDIAN_OLLAMA_MODEL. Unavailable inference falls back to labeled rules. No broker credentials are sent to the model.
- For legacy attribution configure GUARDIAN_HISTORY_DB and GUARDIAN_HISTORY_OWNER for the matching account only. Exact live order, owner and symbol linkage is required. News and sentiment are historical research context when available.
- A sell requires the current position ID, version, quantity and marketable paper limit. Approve or reject requires the server-issued approval UUID. Approval expires after 120 seconds. The limit and quantity are immutable. After a price drop below that limit, reject and review a new request.
- The paper model applies GUARDIAN_BROKERAGE_BPS, GUARDIAN_TAX_BPS and GUARDIAN_CHARGES_BPS per side plus GUARDIAN_FIXED_INR once per simulated round trip. Break-even rounds upward to a ₹0.05 paper tick after estimated fees. The defaults are illustrative. Actual taxes, delivery fees, exchange ticks and broker charges can differ. Confirm actual net results against contract notes.

## Failure handling

Authentication failures require credential renewal or replacement. A data entitlement failure may affect only quotes or candles. Rate limits require backoff. Timeouts, malformed books, missing fills and unresolved instrument mappings must be reconciled before new risk. For a 409 from Guardian, refresh the position, review the pending approval and submit a new command only when the state is understood.

