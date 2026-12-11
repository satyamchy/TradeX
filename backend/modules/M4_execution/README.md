# Trade Execution (Module 4)

For a paper BUY, `handoff.py` retrieves M3's approved decision and passes its intent ID to `ExecutionService.execute_order`. The service reloads the intent for the caller, verifies the execution mode and expiry, then reserves an order before calling `brokers.py`. The paper gateway writes the fill to the trader's local ledger. The Dhan gateway implements the broker API using the DhanHQ Python SDK. The modular paper flow always selects the paper gateway.

Use `service.py` to change order lifecycle rules, `brokers.py` to change the mapping between TradeX and broker responses, and `gateways/` to change the actual broker or ledger operation. M5 starts from a reconciled fill and a confirmed open position.


Owns the broker adapter, paper/Dhan order submission, cancellation, status reconciliation, and fill lifecycle. It accepts only a Module 3 `ApprovedOrderIntent`, validates it again, and does not treat broker acceptance as a confirmed fill.

`ExecutionService` accepts an intent ID and execution mode, loads only a still-approved intent through an injected public lookup, validates its expiry and mandatory fields, and reserves the idempotency key in SQLite before calling a broker adapter. The reservation is retained as `UNKNOWN` if a submission outcome is uncertain; repeating the request returns the existing order and does not blindly submit again. Reconciliation updates fill quantity, remaining quantity, status, rejection reason and append-only event history.

`ExistingTradingGatewayAdapter` wraps an injected instance of the application's existing `TradingGateway`. It does not construct a Dhan client or paper ledger. The existing gateway remains the single broker path and enforces its own live safety checks. Current adapter supports NSE equity market orders only; unsupported exchange or order types fail closed. Live execution is additionally blocked unless the shared application settings explicitly allow it.

Tests use temporary SQLite and fake broker/intent services. They cover approved persisted intents, idempotency, unknown outcomes, partial fills, rejection, reconciliation and adapter payload mapping without network, Dhan credentials or live orders.
