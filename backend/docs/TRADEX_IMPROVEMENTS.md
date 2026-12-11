# Reliability roadmap

These are proposals. Priority P0 means required for trustworthy paper operation, P1 for serious evaluation, P2 for efficiency, and P3 for later product development.

| Order and improvement | Existing problem | Modules | Benefit | Regression risk | Difficulty / size | Priority |
|---|---|---|---|---|---|---|
| 1. Recover and exercise authoritative migration history | Fresh bootstrap and historical migration paths diverge | Storage, all | Reproducible install and upgrade | High for existing accounts | HARD / medium | P0 |
| 2. Specify when M3 may reevaluate one analysis | Replay can return earlier rejection reasons or size under changed inputs | M3/M4 | Fresh risk evaluation while retaining one executable entry | Critical if a new key permits duplicate buying | HARD / medium | P0 |
| 3. Reconcile all uncertain orders after restart | Submission acknowledgement may be lost | M4 | Recovery without duplicate submission | High | HARD / medium | P0 |
| 4. Resume monitoring confirmed open positions | Paper reassessment requires an explicit call | M4/M5 | Detect missed exits and overdue square-off | High | HARD / medium | P0 |
| 5. Enforce market-data age, timeframe and fallback provenance | Daily research and live quotes have different clocks | M2/M3/M5 | Reject stale or mismatched evidence | Medium | MEDIUM / medium | P0 |
| 6. Add a deterministic full-lifecycle acceptance environment | Component tests and live providers cannot reliably produce the same trade | M1-M6 | Reproducible duplicate, crash and partial-fill checks | Low | MEDIUM / medium | P1 |
| 7. Reconcile fill lots, fees and equity curves | Average prices and order update times limit historical accuracy | M4/M6 | Auditable realized returns and drawdown | Medium | HARD / medium | P1 |
| 8. Alert on unavailable feeds, stuck orders and lost events | Health is visible mainly on demand | M2/M4-M6 | Faster incident detection | Low | MEDIUM / small | P1 |
| 9. Pilot single-pass intraday research | Multiple analyst and debate calls drive latency and variable cost | M2 | Benchmark tokens, latency and decision quality on identical data | Medium | HARD / medium | P2 |
| 10. Add replay, backtesting and walk-forward evaluation | Historical outcome groups alone cannot validate strategy edge | M2/M3/M6 | Evaluate realistic signal quality and costs | High for biased conclusions | VERY HARD / major architectural change | P3 |

## Development stages

| Stage | Changes and reason | Modules | Difficulty | Regression risk | Expected benefit |
|---|---|---|---|---|---|
| 1 Must fix | Restore migrations, resolve M3 replay semantics, reconcile uncertain orders and unattended positions | Storage/M3-M5 | Hard | High | Reliable supervised paper runs |
| 2 Stabilize | Exercise crash recovery, concurrent advances and exits, partial fills, stale inputs, authorization and trace correlation | All | Hard | Medium | Repeatable acceptance and accountable positions |
| 3 Optimize | Build timestamped report outside vendor, parallelize independent fetches with concurrency limits, cache by symbol/timeframe/as-of date, budget LLM calls and validate structured output | M2/M6 | Hard | Medium | Measurable cost and latency reduction |
| 4 Improve trading intelligence | Add market/sector context, confidence calibration, tick-size validation, execution costs and out-of-sample replay | M2/M3/M6 | Very hard | High | Credible strategy comparisons |
| 5 Production readiness | Pin dependencies, isolate credentials, test rotation/restore, deploy supervised workers, rehearse emergency stop and reconciliation | All | Hard | High | Operational evidence for a separate live-readiness review |

## Operational difficulty

Scores reflect this checkout. One is easiest and five is hardest.

| Area | Difficulty | Current issue | Improvement |
|---|---:|---|---|
| Python environment | 4 | API and research dependencies differ; project venv lacks pytest | Lock and verify a development environment |
| Environment variables | 3 | Session, account, provider and paper-mode settings interact | Supply validated paper example |
| Fresh database | 2 | Bootstrap creates SQL and ORM tables | Add a preflight schema report |
| Database upgrades | 5 | Alembic directory absent | Restore verified revision chain |
| Redis | 1 | Modular analysis worker uses SQL persistence and an in-process loop | Document single-worker operation |
| Dhan authentication | 4 | Expired credentials block fresh quotes | Provide a read-only credential check |
| External data | 4 | Freshness, fallbacks and throttling vary | Surface coverage and timestamps |
| TradingAgents setup | 4 | Vendored graph and optional clients complicate diagnosis | Pin supported combinations |
| LLM setup | 4 | Model access, quota and token reporting depend on provider | Document a known working configuration |
| FastAPI startup | 2 | Fresh database needs initial administrator | Automate readiness checks |
| Independent modules | 3 | M3-M5 are injected services, without autonomous CLIs | Maintain offline fixtures |
| Complete workflow | 4 | Needs a trader, instrument mapping, research and fresh quotes | Provide deterministic paper acceptance |
| Testing without money | 3 | Paper orders still depend on real data by default | Inject market and analysis providers |
| Debugging and logs | 3 | M6 traces help; gaps remain possible | Link error IDs to operator actions |
| Crash recovery and restart | 5 | Recovering a job differs from reconciling an accepted order | Rehearse crash boundaries |
| Deployment | 4 | Local DBs, worker lifetime and ledger files need coordinated backups | Document a single-instance deployment and restore |

**Developer experience: 5/10.** Module contracts, FastAPI documentation and paper mode make the design accessible. A missing migration chain, provider setup and unresolved replay behavior make reliable operation substantially harder than starting the process.
