# Module 6 activity and evaluation

M6 observes M1 selection, M2 research, M3 decisions, M4 execution and M5 monitoring. The account workflow uses the M2 analysis UUID to follow a trade. The timeline also resolves its earlier M1 candidate and its later position, intent and order IDs. A later entry in the same symbol gets its own timeline.

## Read APIs

All paths start with `/api/v1/activity`. Account reads require the existing authenticated session and are scoped to the signed-in user's ID.

| GET | Result |
| --- | --- |
| `/api/v1/activity?module=M4&symbol=RELIANCE` | Recent activity, including UTC timestamp, correlation ID, projected inputs and outputs, duration in ms, status and error code |
| `/timeline/{analysis_id}` | Chronological observed events for an entry and its exits |
| `/timeline/{analysis_id}?view=records` | Chronological persisted selection, job state, decisions, execution journal and position triggers from the trading database |
| `/errors?module=M4` | Rejections, exceptions and unknown execution outcomes |
| `/durations` | Event counts, average and maximum durations by module and action |
| `/usage` | Data-tool invocations, vendor fetches, instrumented Dhan HTTP/SDK calls and LangChain model calls with reported tokens |
| `/performance?mode=PAPER&min_samples=3` | Realized results, strategy/model/indicator/confidence comparisons and historical profitable or unprofitable groups |
| `/health` | Writer readiness and telemetry dropped by this process |

Activity, errors and timelines accept `limit` and `offset`. Activity, errors, durations and usage accept timezone-aware `after` (inclusive) and `before` (exclusive). A CLI research batch uses the same configured activity store. Administrators can select its separate namespace with `source=cli`. Use the event's correlation UUID for a CLI timeline. Its `engine_reference` identifies the saved standalone research result.

## What the records mean

- M1 records manual seed/selection outcomes and ranking scores. M2 records research attempts, recommendations, provider/method, data size, verified OHLCV and indicator values when the verified snapshot tool supplies them. M3 records decision reasons, sizing limits and approved intent parameters. M4 distinguishes execution requests, broker submissions, cancellations, polls and reconciled order state. The current M4 interface exposes no order amendment operation.
- M5 records observed prices, unrealized P&L, rule thresholds, trigger IDs, the exit handoff and confirmed closure in the paper workflow. Price history follows actual monitoring evaluations. Repeated reads of the same state are deduplicated.
- A single tool invocation can produce several vendor fetches. A fetch can use a cache or several network requests. Usage counts each layer separately. SDK-internal requests and transparent retries can be opaque. Missing provider token counts are null. Recommendation events also carry the existing run-level token totals where reported.
- Queue capacity is 4,096 events per process. A background thread commits batches of up to 128 to a WAL SQLite file beside the trading database, with the suffix `.activity.sqlite3`. Detailed events expire after 90 days. A compact index keeps one attribution per owner, analysis and observed indicator or model for historical comparisons. Original trades, reports and order events stay in their existing stores.
- Observational delivery is best effort. Queue saturation, a write failure or abrupt shutdown can leave gaps. The persisted timeline view and fill-based performance use the source records independently. Inputs and outputs use field allowlists. Headers, credentials, raw prompts, research text, provider bodies and exception messages are excluded.

## Performance definitions

The reporting unit is one long position per owner and execution mode. M6 joins confirmed filled quantities and average fill prices to the entry and exit intents. Gross realized P&L includes partial exits. Win rate, profit factor and profitable/unprofitable patterns use fully closed positions. A breakeven counts in the win-rate denominator. Profit factor is null when gross losses are zero.

Maximum drawdown is the largest peak-to-trough decline in cumulative realized P&L, in currency units, starting at zero. The execution journal retains cumulative quantities and each order's latest average fill price. The curve therefore books each exit order's realized amount at its recorded update time. Intrafill and unrealized drawdowns and fees are outside that calculation. Mean planned reward-to-risk uses the entry intent's target, reference price and stop.

Each observed model and indicator receives that position in its comparison group. Older analyses fall back to their recorded quick and deep model names. These groups can overlap. Unknown confidence or unavailable attribution appears as `unknown`. Confidence bands use a numeric 0-100 score when an analysis supplies one. Pattern labels describe historical net closed P&L and include sample size. Missing or ambiguous fills are counted in the exclusions.

## INTRADAY audit

| Requested in the attachment | Current implementation |
| --- | --- |
| One prepared report and one LLM call | The CLI `INTRADAY` preset selects market, social and news. Each analyst may use up to three tool rounds. The graph still runs research and risk debates. The manual paper seed selects `INTRADAY_LIGHT`, with one market analyst, up to two tool rounds and both debates. |
| Live/daily OHLC and 5/15-minute candles | The M2 price path uses daily candles. It can use Dhan historical charts and configured Yahoo fallback. A unified timestamped live and multi-timeframe input is missing. |
| Technicals, volume and price action | The verified daily snapshot supports OHLCV, RSI, MACD, 10 EMA, SMAs, ATR and Bollinger bands. VWMA is available as a tool indicator. A structured intraday VWAP, pressure, breakout, pattern and support/resistance report is missing. |
| Market, stock and sentiment context | Indian news queries, company identity and analyst news/social tools exist. The profile skips the fundamentals analyst. M2 does not assemble the requested index, sector, market-cap, 52-week, delivery and derivatives fields into one per-stock report with source, timestamp and availability. |
| NSE/BSE tool restrictions | The news analyst still offers FRED macro and prediction-market tools. |
| M2 recommendation and M3 approval | M2 normalizes BUY/HOLD/SELL/REVIEW and preserves its source rating. Structured entry zone, suggested stop/target, reward-to-risk and calibrated confidence are missing from the M2 handoff. M3 independently validates risk, sizes the position and approves an executable intent. |

The profile definitions are in `M2_tradingagents/profiles.py`, the graph runner in `M2_tradingagents/service.py`, the manual profile selection in `pipeline/paper_trading.py`, and the normalized handoff in `M2_tradingagents/analysis/seed_provider.py`. A future single-call implementation would add a Module 2 report builder and route the INTRADAY runner and handoff through it. Token savings need measurement on comparable inputs.
