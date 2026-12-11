# TradeX pipeline review: logic problems and the plan for Module 3

Severity: **H** = can lose money or break trust in the system, **M** = will hurt in production, **L** = polish.
Status: **Done** = fixed in Module 2 already, **Open** = needs a decision/work.

## A. Module 2 (AI analysis): what is still open

| # | Sev | Problem | Why it matters | Suggested fix | Status |
|---|---|---|---|---|---|
| A1 | H | **Analysis is daily-bar, minutes slow, but trading is intraday.** Agents read daily candles; one stock takes minutes. | A rating made from yesterday's close can be stale by 10:15. Using it as an intraday trigger is a logic mismatch. | Run Module 2 **pre-market** (e.g. 08:30 IST) as a watchlist/bias generator. Module 3 decides entry from **live** data and rules. | Open (design) |
| A2 | H | **The HTTP endpoint blocks for minutes.** | Timeouts, duplicate clicks, duplicate cost. | Background job + `GET /results/{id}` polling (queue: FastAPI BackgroundTasks first, Celery/RQ later). | Open |
| A3 | M | **No freshness field.** Module 3 can read an old result as new. | Acting on yesterday's BUY. | Add `valid_until` to the response (or let Module 3 enforce `completed_at` age + `analysis_date == today`). | Open |
| A4 | M | **No cache/idempotency.** Same stock analysed twice = paid twice. | Cost, rate limits. | Cache keyed by (ticker, date, profile, knowledge version, model) with a TTL. | Open |
| A5 | M | **Batch cap is 100 stocks.** 100 x dozens of LLM calls. | Surprise bill. | Lower the cap (e.g. 20) and add a per-day budget guard. | Open |
| A6 | M | **Router has no authentication.** | Anyone reaching the API can spend your LLM money. | Auth dependency on the router (the `can_use_dhan` hook shows where). | Open |
| A7 | M | **Entry/stop/target/time-horizon exist but are buried in text.** The Trader and Portfolio Manager produce them as structured fields; upstream renders them as `**Entry Price**:`, `**Stop Loss**:`, `**Price Target**:`, `**Time Horizon**:` lines. | Module 3 only gets free text. | Parse those labelled lines into `trade_hints`. Module 3 treats them as **advisory only**. | Open (easy win) |
| A8 | M | **No token/cost accounting.** | Cannot see what a signal cost. | Record LLM usage per analysis. | Open |
| A9 | M | **TradingAgents' memory log learns from its own past ratings, not from your executed trades.** | Its "lessons" may reflect trades you never took. | Know it exists; consider disabling or feeding real outcomes later. | Open |
| A10 | M | **Knowledge text steers every agent and (later) a UI can edit it.** | Prompt-injection / wrong-rule risk. | Role-restrict edits, keep version history (each result already stores the knowledge `version` hash). | Open (when UI exists) |
| A11 | L | Dhan data adjusted for splits/bonus? **Unverified.** | Moving averages could jump at a corporate action. | Check one split stock before trusting long indicators from Dhan. | Open |
| A12 | M | Social sentiment sources are US-centric; fundamentals are Yahoo-only for today's date. | Thin sentiment for NSE names. | Accept for now; later add an Indian news/sentiment vendor. | Open |
| A13 | H | Retry on rate limits, secret leaks in errors, duplicated risk text, missing bull/bear text, REVIEW treated as HOLD. | | | **Done** |
| A14 | H | Dhan down + fallback off must not trade on missing data. | | `DHAN_FAILED` -> `rating: REVIEW`. | **Done** |

## B. Cross-module logic problems (from your five-module spec)

1. **Instrument identity is lost between modules.** M1 has `symbol + security_id + exchange`; M2 returns `RELIANCE.NS`; M3's request has only `symbol`; M4 needs `security_id`. *Fix:* one shared `Instrument {symbol, exchange, security_id}` object passed unchanged through M1 -> M5.
2. **M3's request is just `analysis_id + ai_rating`.** M3 must load the analysis and check it. *Fix:* a neutral shared `AnalysisSignal` contract (see C2) so M3 never imports TradingAgents code.
3. **SELL is ambiguous.** For a cash-segment, long-only intraday system, SELL means "exit if held", not "short". *Fix:* decide it explicitly in M3 config (`allow_short`).
4. **Reassessment (M5 -> M2) loses the position.** Upstream supports a `portfolio` context (cash + positions) so the agents judge "hold / trim / exit", not "fresh entry". *Fix:* when we reach M5, pass entry price and quantity into M2.
5. **Two decisions can spend the same capital at the same moment.** *Fix:* M3 reserves capital in one database transaction before approving.
6. **Duplicate decisions.** *Fix:* unique key `(symbol, trade_date, strategy)` and an idempotent `decision_id`; M4 already uses `idempotency_key`.
7. **No fail-closed rules written down.** M2 `FAILED`/`REVIEW`, stale analysis, missing live price, market closed, broker down: all must mean **no trade**.
8. **No global kill switch / daily loss limit / trade-count limit.** These belong in M3's risk validator.
9. **No market calendar.** Holidays, weekends, pre-open, square-off time (MIS) must gate M1/M3.
10. **No end-to-end audit trail.** *Fix:* a correlation chain `analysis_id -> decision_id -> order_id -> position_id`, stored with the config version used.
11. **Stop-loss must never wait for AI.** Your spec says so: keep it a hard rule in M5.

## C. Module 3: approach

### C1. Principles
* **Deterministic.** No LLM anywhere in Module 3. Same inputs -> same decision (replayable).
* **Independent of TradingAgents.** It depends only on a small shared contract.
* **Fail closed.** Any missing, stale or doubtful input -> `REJECTED` with a reason code.
* **Pure rules + thin adapters.** Rules are pure functions (easy to test); prices, capital and positions come through interfaces ("ports") with fakes for tests and Dhan for production.
* **Every decision is explainable:** it stores each check (pass/fail, value, limit) and the config version.

### C2. Input contract (neutral, shared)
```
AnalysisSignal { analysis_id, instrument{symbol, exchange, security_id},
                 status, rating (BUY|HOLD|SELL|REVIEW), source_rating,
                 analysis_date, completed_at, data_source, warnings[], trade_hints? }
```
Module 2 gets a one-line mapper to produce it. Module 3 ignores the research text (kept only for audit links).

### C3. The five parts you listed, with the rules I would start with
1. **Signal Evaluator** - Is the AI signal usable? Status `COMPLETED`; rating `BUY` or `SELL` (never `REVIEW`/`HOLD` -> no action); fresh (`analysis_date` = today and age below a limit); `data_source` not `DHAN_FAILED`; no blocking warning codes; strategy compatibility (INTRADAY long-only: SELL only exits an existing position). `source_rating` sets a size multiplier (Buy = full, Overweight = half).
2. **Entry/Exit Validator** - Is *now* a good time? Market open; outside the first minutes after the open and before square-off; live quote fresh (seconds, not minutes); price inside circuit limits; minimum liquidity; price has not moved more than X% from the analysis close (else the signal is stale). Computes entry (limit price with a small buffer), stop-loss (percent or ATR based, from config) and target (R-multiple, e.g. 2R).
3. **Position Sizer** - `quantity = floor(risk_amount / (entry - stop))`, where `risk_amount = capital x risk_per_trade%`. Then cap by max position value, available cash/margin, minimum 1 share. Zero quantity -> reject. Never rounds up.
4. **Risk Validator** - Portfolio limits: max open positions, max exposure per stock, max daily loss (kill switch), max trades per day, no existing position/pending order in the symbol, cooldown after a stop-out, minimum reward-to-risk (e.g. >= 1.5), global kill switch flag. Capital reservation happens here, atomically.
5. **Order Intent Generator** - Builds the persisted `OrderIntent` (`APPROVED`/`REJECTED`, quantity, entry, stop, target, risk amount, reason codes, inputs snapshot, config version, `decision_id`). **Only approved, saved intents go to Module 4.**

### C4. Output
```
{ decision_id, analysis_id, instrument, decision: BUY|SELL|HOLD|REJECT,
  status: APPROVED|REJECTED, quantity, entry_price, stop_loss, target, risk_amount,
  reasons[] (codes + text), checks[] (name, passed, value, limit), config_version }
```
Your spec's example is a subset of this.

### C5. Build order (each step has tests before the next)
1. Shared contracts + risk config schema (YAML/env now, DB/UI later, versioned).
2. The pure rule functions with table-driven tests (every reject path, every boundary).
3. Ports with fakes: live prices, capital, positions, clock/calendar. Then the Dhan adapters.
4. Service that runs the five parts, persists decision + checks, reserves capital in a transaction.
5. Router/CLI, then a **contract test** that feeds a real Module 2 JSON into Module 3.
6. Property tests: quantity never exceeds risk or cash; same inputs -> same decision.

### C6. What I need from you to start
1. **Upload the current Module 3 code** (and the shared contracts, DB models, and the Module 1 folder). I will review it first, the same way I reviewed Module 2, before changing anything.
2. **Decisions:** long-only or shorting allowed? Product type (intraday MIS or delivery)? Capital and risk per trade %? Max open positions and daily loss limit? Stop/target method (percent, ATR, R-multiple)? Square-off time? Which database (SQLAlchemy + SQLite/Postgres)?
3. How Module 3 will obtain live prices (Dhan quote API through your Module 4 SDK wrapper, or its own client).
