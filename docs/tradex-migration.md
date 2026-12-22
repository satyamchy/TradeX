# TradeX PostgreSQL migration plan

The [target SQL](tradex-target.sql) creates 15 core tables in a new schema named
`tradex_target`. Run it once in an empty scratch database with
`psql -X -v ON_ERROR_STOP=1 -f docs/tradex-target.sql`. It does not copy data or
switch the [running desk](database.md). Keep SQLite tests for the current desk
and exercise the new constraints on PostgreSQL.

## Alembic rollout

1. Take a restorable backup and rehearse on a copy. Inventory foreign keys,
   saved links, session claims, viewer grants and all JSON identifiers. Record
   counts and cash, reserved funds, quantities and realized P&L by user and wallet.
2. Create the target tables in an additive revision. Keep a migration mapping
   keyed by source table, original owner and original text ID. Allocate integers
   with identity defaults and capture them with RETURNING. Keep aliases for old
   links and treat [display numbers](short-id-plan.md) separately.
3. Backfill in the order below. Use a transaction per owner after creating all
   identities. Make retries reuse the mapping. Stop on ambiguous ownership,
   missing required values or a reconciliation mismatch.
4. Port SQLAlchemy models, authenticated queries, routes, UI and workers together.
   RLS is enabled without policies. Before granting access, define and test
   policies for the application role, including ownership through orders for
   fills. Keep browser roles unprivileged. Maintain updated_at on writes.
5. Pause submissions and monitoring, drain jobs, reconcile outstanding broker
   orders and copy final changes. Compare totals, histories, role permissions
   and duplicate-request behavior. Start one instance in paper mode. Verify
   login, scanner restart, partial fills, Guardian and journey lookup.
6. Before new writes, rollback can switch back to the original schema and build.
   After writes, freeze both systems and reconcile or replay the delta before
   restoring service. Never resubmit broker orders during rollback.

## Backfill and compatibility

| Current records | Destination and retention |
| --- | --- |
| users, sessions | Map active to is_active. Collect missing names. Preserve bootstrap ownership and viewer grants separately from created_by. Keep session revocation support and reissue tokens at cutover. |
| user_broker_accounts | Preserve encrypted client and token values and unique fingerprints. Use client_id for the stable fingerprint and credentials_encrypted for the encrypted identity. Verify decryption before enabling connections. |
| scanner_profiles, scanner_runs, scanner_results | Map profiles to watchlists and shortlisted results to stock_discoveries with one stable UUID per run. Retain run progress, zero-result runs, rejection counts and ordering. |
| candidate_batches, stock_candidates, stock_analyses | Preserve queues, validation errors, request keys, attempts and failures. Resolve instrument and optional discovery through the candidate. Copy each report separately. Keep technical profiles distinct from verified strategy versions. |
| paper_wallets, trading_events | Extract decimal balances and open positions. Preserve replay cursors and risk state per wallet. Import confirmed fills only when order identity and execution reference are known. Retain the original ledger for unresolved events. |
| guardian_settings | Match by owner and position reference. Copy high-water marks, monitoring rules and dated reports to positions and position_analyses. Expire unbound approvals and request fresh consent. |
| operation_requests, activity_logs | Retain non-order deduplication keys. Map order requests to stable UUIDs. Redact secrets before copying logs and group related events by correlation_id. |

Keep auxiliary tables until their callers and equivalent retention have been
verified. The 15 core tables alone cannot preserve all current behavior.
For strategy_scope use zero for system strategies, the owner ID for private
strategies and NULL when strategy_id is absent.

## Runtime contracts

In Settings → AI Providers, support adding, editing, removing, testing and
switching models. Show a masked key indicator. Encrypt replacement keys on the
server and keep secrets out of JSON, logs and responses. Allow only approved
endpoints, including redirects. Clear the old default and set the new one in
one transaction. Reject removal while assigned or clear assignments atomically.

Resolve ai_config[agent].provider_id for stock_discovery, stock_analysis or
position_guardian, then the user's active default when unassigned, then
owner-authorized environment defaults. Recheck ownership and active status
on every request including tests. Fail closed on invalid assignments or
provider errors. Reset clears overrides and default selection. Preserve model
history on analyses and check lengths before copying provider and model names
into the narrower historical columns.

Lock the order, wallet and position when posting fills. Deduplicate execution
references, check cumulative quantity and copy purchase exit conditions on
the first fill. Independently enforce loss approval in the backend. Bind each
approval to an immutable order intent including owner, account, mode, side,
instrument, quantity, price terms and position. Validate that any linked
Guardian report belongs to that position. Atomically consume only an approved,
unexpired matching row and record the submission intent in the same transaction.
Require exactly one affected row. Reconcile unknown broker responses before
retrying. Test concurrent consumption and duplicate fill delivery.
