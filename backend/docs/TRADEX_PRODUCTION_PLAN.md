# TradeX: production plan for the pipeline problems

Not financial or legal advice. Dhan facts below come from Dhan's documentation, release notes and
Dhan community announcements (found by web search). I did **not** test them on your account.
"Assumption" marks anything I could not confirm.

## 0. The idea in one paragraph

Dhan is the **source of truth** for money, positions and orders. TradeX keeps only a *reservation
layer* on top of it (to stop two decisions spending the same money before Dhan shows it). Check Dhan at
**two points**: when Module 3 decides, and again right before Module 4 sends the order. Module 2
becomes a **pre-market bias generator**, not an entry trigger.

## 1. Check the Dhan account before buying (yes, do it twice)

| Check | Dhan API (v2) | Rule | If it fails |
|---|---|---|---|
| Token valid, API reachable | any cheap call, e.g. `GET /fundlimit` | must succeed | REJECT `BROKER_UNREACHABLE`, alert |
| Orders will be accepted from this server | Get Static IP endpoint | current IP = registered IP | halt trading, alert |
| Free money | `GET /fundlimit` | `available - our active reservations - buffer >= needed` | REJECT `INSUFFICIENT_FUNDS` |
| Exact margin for this order | `POST /margincalculator` (price, qty, product type) | required margin <= available. Values are indicative, valid for the current session | REJECT `INSUFFICIENT_MARGIN` |
| Already in the stock? | `GET /positions`, `GET /holdings` | no second entry (no averaging up unless configured) | REJECT `ALREADY_HELD` |
| Something already pending? | `GET /orders` | no open order for the same symbol and side | REJECT `ORDER_PENDING` |
| For SELL: do we own it? | positions (intraday) / holdings (delivery) | `sell qty <= held qty - pending sell qty` | REJECT `NO_POSITION_TO_SELL` |
| Instrument is right | our instrument master (section 2.3) | symbol, exchange and security_id agree | REJECT `INSTRUMENT_MISMATCH` |

**Checkpoint 1: Module 3 (decision time):** all rows, used to *size* and *approve*.
**Checkpoint 2: Module 4 (just before sending):** funds, margin, positions and pending orders again, because
seconds or minutes have passed. This one is a hard gate: it can only say go or no-go, never change the plan.

Related Dhan facts that shape the design:
* Market orders sent through the API are converted to **limit orders with Market Price Protection**. Always send LIMIT with an explicit price and track the status yourself.
* Order rate limit is **10 orders per second**. Data API: seconds-timeframe candles limited to 5 requests per second, 1,00,000 requests per day.
* **Static IP is mandatory** for placing, modifying and cancelling orders (since 1 April 2026). You can register a primary and a secondary IP; changing an IP is limited (reported as once every 7 days).
* Orders carry a `correlationId`, and orders can be fetched by it. Live order updates (WebSocket) return `CorrelationId` and `Remarks`.
* Kill switch, P&L-based auto exit, Super Orders, Forever orders and eDIS (T-PIN) APIs exist. Selling delivery shares needs eDIS authorisation.

## 2. The problems and their production solutions

### 2.1 Timing mismatch (daily bars, minutes of analysis vs intraday trading)
**Solution: plan, then trigger.**
* **Phase A, pre-market (about 08:00 to 08:45 IST):** Module 1 builds the watchlist, Module 2 analyses it in the background, results are stored as signals with a `valid_until`.
* **Phase B, market hours:** Module 3 runs a *trigger evaluator* over the watchlist using **live** Dhan data (quote/market feed, intraday candles). A stock only becomes a trade when live conditions agree with the AI bias: quote fresh, not in the first minutes after the open, price within a band of the reference, liquidity ok, before the cut-off time.
* Module 2 runs again only for reassessment of a held position (Module 5) or an explicit event, with a per-symbol cooldown.

### 2.2 Blocking endpoint
**Solution: job API + worker.**
* `POST /m2/jobs` returns `202` and a `job_id`; `GET /m2/jobs/{id}` returns status/result. Statuses: QUEUED, RUNNING, COMPLETED, FAILED, CANCELLED.
* **Level 1 (single server):** a `analysis_jobs` table plus one worker process that polls it. Jobs survive restarts; a heartbeat column lets a supervisor requeue a dead job.
* **Level 2 (scale):** Redis-backed queue (RQ, Celery or ARQ) with separate worker processes, a concurrency limit per LLM provider (rate-limit tokens), retries with backoff, a dead-letter queue, a hard per-job timeout (e.g. 15 minutes).
* Completion is announced to Module 3 by an event (Redis pub/sub) or by polling.
* The existing `analyze()` function stays as the worker's unit of work, so no rewrite.

### 2.3 Identity lost between modules
**Solution: one `Instrument` object created by one resolver.**
* Daily job loads **Dhan's instrument list** into an `instruments` table (the official SDK has `fetch_security_list`).
* `Instrument { symbol, exchange, segment, security_id, isin, tick_size, lot_size, trading_symbol }`. Module 1 creates it; every module passes it **unchanged**; Module 2 echoes it back in its result.
* Module 4 refuses any order whose `security_id` does not match `symbol` in the master. A wrong id buys the wrong stock, so this is a hard check.
* The Yahoo ticker (`RELIANCE.NS`) is *derived* from the Instrument, never stored as identity.

### 2.4 SELL is ambiguous
**Solution: an explicit decision table in Module 3 config (`allow_short: false`).**

| AI rating | Position (from Dhan) | Result |
|---|---|---|
| BUY | flat | entry candidate |
| BUY | already long | no action (unless adding is configured) |
| SELL | long | **exit** (still goes through Module 3, sized to held qty) |
| SELL | flat | REJECT `NO_POSITION_TO_SELL` (unless shorting is enabled for intraday) |
| HOLD | any | no action |
| REVIEW / FAILED | any | REJECT |

Mandatory exits (stop-loss, square-off time) never wait for AI and never go through entry rules; they use their own path in Module 5 to 4.

### 2.5 Capital race
**Solution: reservations in one database transaction (use PostgreSQL in production).**
```sql
BEGIN;
SELECT * FROM account_state WHERE account_id = :a FOR UPDATE;      -- serialises every reservation
-- broker_available = fresh Dhan /fundlimit value (age <= 10 s), stored on account_state
SELECT COALESCE(SUM(amount),0) FROM capital_reservations
 WHERE account_id = :a AND status = 'ACTIVE';
-- approve only if  needed + buffer <= broker_available - reserved
INSERT INTO capital_reservations(decision_id, amount, status, expires_at)
VALUES (:d, :needed, 'ACTIVE', now() + interval '10 minutes');
COMMIT;
```
* Lifecycle: ACTIVE -> CONSUMED (order filled) / RELEASED (rejected, cancelled, expired).
* **Double-count rule:** release/consume a reservation only after a Dhan funds snapshot taken **after** the fill is stored; otherwise a stale (high) balance lets the next decision overspend.
* Also: unique key `(symbol, trade_date, strategy)` on decisions, and a unique `idempotency_key` on orders.
* Reconciler job every few minutes: ledger vs Dhan funds/positions/orders. Drift beyond a tolerance halts new entries and alerts.
* **Never blindly retry an order write.** After a timeout, look the order up by `correlationId` (use the `decision_id`) before deciding to resend.

### 2.6 Open items
| Item | Production solution |
|---|---|
| Freshness | Module 2 returns `valid_until` (from profile TTL: INTRADAY until about 14:30 IST same day, SWING until next close). Module 3 enforces `now < valid_until` and `analysis_date == trade_date`. |
| Cache | Key = (ticker, date, profile, knowledge version, model, prompt version) in Redis/DB with TTL. **Single-flight:** if the same key is already running, attach to that job. `force=true` bypasses. |
| Authentication | OAuth2/JWT or API keys with roles and scopes (`m2:read`, `m2:analyze`, `m2:dhan`, `admin`), per-user rate limits (Redis), router behind a gateway/VPN. Secrets in AWS Secrets Manager or similar, never in `.env` on a server. |
| Batch cap / surprise bill | Hard cap per request (<= 20), per-user and per-day quotas, **cost estimate before running**, LLM usage recorded per analysis (tokens and cost), a daily budget that rejects new jobs with `429` and alerts at 80 %. |

## 3. Production operations

**Topology.** Docker images on AWS. API (stateless, several copies) + M2 workers + execution/monitoring workers (long running: order-update and market-feed WebSockets) + Redis + PostgreSQL. **Order traffic must leave through a fixed IP** (Elastic IP / NAT gateway EIP) registered with Dhan as primary, plus a secondary for failover; register the secondary early because IP changes are rate-limited.

**Layers of protection (so one failure is not fatal).**
1. Module 3 rules (limits, sizing, freshness).
2. Module 4 pre-send Dhan check.
3. Broker-side protection: place stop-loss/target with the entry using Dhan **Super Orders** where they fit (assumption: check which product types they support), so a stop exists even if your app dies. Plus Dhan's **P&L-based auto exit** and **kill switch** as the last line.
4. Your own global kill flag (one switch that stops all new entries).

**Order lifecycle.** State machine: INTENT_APPROVED, SUBMITTED, PARTIAL, TRADED, REJECTED, CANCELLED, UNKNOWN. Drive it from order-update WebSocket **and** a polling reconciler. `UNKNOWN` (no answer) is resolved by a `correlationId` lookup, never by resending.

**Observability.** One correlation chain `analysis_id -> decision_id -> order_id -> position_id` in every log line and table. Metrics: queue depth, job duration, LLM spend, reject reasons, reconcile drift, token expiry, IP mismatch. Alerts to Telegram/Slack/email for each.

**Rollout gates (do not skip).**
1. Unit + contract tests per module (Module 2 already has 112).
2. **Shadow mode, 2 to 4 weeks:** the full pipeline runs, orders are logged but not sent. Compare decisions with what the market did.
3. **Live with tiny capital and hard caps** (max amount per trade, max trades per day) for another few weeks.
4. Raise limits only after the reconciler shows no drift and no unexplained rejects.

**Compliance.** Dhan states that all API orders are treated as algo orders and that staying under 10 orders per second needs no exchange algo registration for retail users. Rules change: confirm the current position with Dhan/SEBI before going live.

## 4. Build order

| Phase | What | Where |
|---|---|---|
| 0 (small, safe) | Shared `contracts` (`Instrument`, `AnalysisSignal`); `valid_until`; batch cap; `Instrument` echoed by Module 2 | M2 + shared |
| 1 | Job API + worker + cache + usage tracking + auth hook | M2 |
| 2 | Module 3: rules, Dhan account ports (with fakes), reservations ledger, decision store | M3 |
| 3 | Module 4 hardening: pre-send check, correlationId flow, order state machine, reconciler | M4 |
| 4 | Trigger evaluator + Module 5 reassessment with position context | M3, M5 |
| 5 | Shadow mode, dashboards, go-live gates | all |

## 5. Decisions I need from you
1. Intraday (MIS) or delivery (CNC), or both? Is shorting ever allowed?
2. Capital, risk per trade %, max open positions, daily loss limit.
3. Database: PostgreSQL available? (SQLite is fine for local dev only.)
4. Where will it run (AWS?) and can it get a fixed IP?
5. Upload the current Module 3, Module 4 and shared contracts so I can review them before changing anything.
