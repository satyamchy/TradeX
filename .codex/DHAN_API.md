# DhanHQ API v2 for TradeX

Paper history failures identify the symbol, candle stage and interval using a fixed diagnostic message. Never persist raw SDK error bodies. Dhan account authentication and Data API entitlement are separate checks. Codes DH-902 and 806 warrant checking [Data API access](https://github.com/dhan-oss/dhanhq-skills/blob/main/skills/dhanhq/references/error-codes.md). Renewal alone does not grant access.

The dashboard reports saved token state, expiry and eligibility separately from recent successful candle reads. A locally active token is not a broker login test. Paper log exports exclude credentials, renewal metadata and raw provider payloads. No new Dhan calls are made for these indicators.

Scheduled paper sessions prefer Dhan. A missing link, denied request, provider error or stale candle allows one complete Yahoo Finance watchlist read. Data denial suppresses Dhan history attempts for an hour. Authentication failures use Account.maintain under existing Web renewal and opt-in recovery checks. A successful rotation allows one immediate history retry. In-app alerts identify unresolved problems. Never use Yahoo in the live gateway or substitute DEMO. No new Dhan endpoints.

**Reviewed 25 December 2026** against the working tree, the 25 November 2026 Dhan export and the supplied `Dhan-Cursor.zip`. This is the single Dhan API reference for this repository. It records broker contracts, existing Python entry points and requirements for future work. It does not enable any API, scheduler or trading permission.

[Current implementation](#current-implementation) · [Service design](#service-design) · [Authentication](#authentication-and-renewal) · [Manual refresh](#manual-refresh-and-caching) · [Stock selection](#stock-selection-and-instruments) · [Candles](#historical-data-and-provider-selection) · [Orders and risk](#orders-portfolio-and-risk) · [Feeds](#websockets-and-postbacks) · [Limits](#rate-limits-and-errors) · [Offline checks](#offline-checks) · [HTTP registry](#http-registry)

**Manual by default.** Use Fetch existing session after a reload, Refresh view for local projections, Refresh Dhan books for account data and Fetch candles for market data. A workspace stream requires explicit activation. Live trading is disabled by default. Always monitor actual exposure directly at the broker. No background job manages exits.

## Current implementation

M4 owns SDK, authentication and HTTP transport in [gateways](../backend/modules/M4_execution/gateways/). Use the gateways directly within M4. The old import aliases were removed. M4 connection.py coordinates desk authentication and models/broker_account.py stores credential metadata. Provider selection and normalization stay in modules/M2_tradingagents/analysis/history.py. M2 retains frame validation, throttling, retries and fixture injection. M4 daily_candles resolves credentials and sends each historical read.

The command service checks authorization, risk and exposure and commits a sent intent before M4 submit_ioc. It then reconciles by correlation ID. The modular pipeline enters M4 through [execute_order](../backend/modules/M4_execution/orders.py). It loads the owner-scoped decision and verifies the persisted intent before delegating to the execution service. This internal function grants no live authority. The modular dispatcher allows only named SDK operations. Order modification remains reference-only.

Guardian analysis with usable intraday evidence may request the prior year of daily bars through the market service. DEMO skips this read. Missing daily history leaves the optional 200-session average unavailable. Advice cannot authorize trades.

Paths below are relative to the repository root. The registry uses **Implemented** for a located call, **Partial** for narrower or legacy coverage and **Read adapter** for shared JSON reads and **Future** for registry-only contracts. A call site does not establish broker acceptance, current entitlement, UI availability or production readiness. The ZIP's `call` names are OpenAPI operation IDs, not importable TradeX functions.

| Area | Existing entry points and actual behavior |
|---|---|
| Dashboard authentication | [connection.connect(factory, uid, body)](../backend/modules/M4_execution/connection.py) calls `get_fund_limits` and compares `dhanClientId`. [save_credentials](../backend/models/broker_account.py) locks the settings row, fingerprints the ID and token and encrypts both via [shared security](../backend/utils/encryption.py). The desk uses user-supplied credentials. App login and Dhan authorization are separate. |
| Broker reads | [DhanBroker(client, token)](../backend/modules/M4_execution/gateways/desk_broker.py) builds the SDK session. `read(method, *args)` unwraps SDK success and classifies some failures. `account()` retrieves funds and four books, then may add quotes and page 0 of recent trade history for holdings. It is a multi-call operation. `resolve(symbol)` caches the NSE equity master for six hours. `history(symbol, start, end)` requests one-minute bars. `quotes(symbols)` uses full quotes. |
| Research | [Market](../backend/modules/M2_tradingagents/analysis/market.py) delegates real history to [History.read](../backend/modules/M2_tradingagents/analysis/history.py). AUTO defaults to Dhan then Yahoo on denial. Query accepts NSE/BSE, minutes 1/5/15/25/30/60 or 1440 daily, inclusive start/end and refresh. DEMO is synthetic. |

| Discovery and screening | [LocalNseInstrumentResolver.resolve(symbol, exchange)](../backend/modules/M1_stock_selection/instrument_master.py) handles local mapping. The [scanner](../backend/modules/M1_stock_selection/scanner/service.py) selects [Dhan or Yahoo providers](../backend/modules/M1_stock_selection/scanner/providers.py), a bounded manual cache and [local indicators](../backend/modules/M1_stock_selection/scanner/indicators.py). [Profile](../backend/schemas/m1_discovery_schema.py) defaults to AUTO and supports 5/15 minutes. `AUTOMATIC` describes universe selection. It does not select fallback. Yahoo downloads one month with `.NS` or `^NSEI`. |
| Daily analysis | [M2 dhan_data.py](../backend/modules/M2_tradingagents/dhan_data.py) has `DhanPlan`, `DhanHistoricalClient.daily(plan, from_date, to_exclusive)`, `get_daily_frame(plan, as_of_date)` and per-run accounting. [M2 routing](../backend/modules/M2_tradingagents/service.py) supports optional Yahoo fallback for a broader set of failures. This is independent of the desk and its intraday errors. |
| Execution | [Command sessions](../backend/modules/M3_decision_engine/session/trading.py) check explicit authorization. [live_service.ready, dispatch and reconcile](../backend/modules/M3_decision_engine/session/live.py) check deployment, account, hours, exposure, limits and order state. The path persists a sent intent before an NSE equity `INTRADAY LIMIT IOC` call, then looks up its correlation ID. [analysis_service.evaluate](../backend/modules/M3_decision_engine/session/evaluation.py) evaluates supplied inputs. |
| Separate execution gateway | [M4 dhan_gateway](../backend/modules/M4_execution/gateways/dhan_gateway.py) also has async balance, books, order lookup, cancel, market and stop-market helpers, `security_master`, `resolve_security_id`, `quote_prices` and `fetch_intraday_candles(symbol, security_id, creds=None)`. The latter requests 15 minutes with both dates set to today. [modules/M4_execution/gateways/dhan_gateway.py](../backend/modules/M4_execution/gateways/dhan_gateway.py) aliases M4. Preserve the [trading gateway](../backend/modules/M4_execution/gateways/trading_gateway.py) paper boundary. |
| Renewal | [Account](../backend/modules/M4_execution/gateways/dhan_auth.py) owns startup checks and the two-hour deadline for linked Web tokens. Encrypted metadata lives in user settings. Legacy renewal helpers delegate to this manager. |
| Background activity | [desk.main](../backend/main.py) schedules credential maintenance only. [useDesk](../frontend/src/hooks/useDesk.ts) streams local snapshots on demand. Command cycles, broker refresh and simulated monitoring are separate explicit actions. |

[Settings](../backend/config/settings.py) default to `TRADING_MODE=paper` and `LIVE_TRADING_ENABLED=false`. The live gate checks production, live mode and the enable flag together. The command path additionally checks `DHAN_LIVE_READY`, explicit session consent and date-bound authorization. Do not infer that every gateway has identical checks or that a paper-only screen makes the backend read-only.

**Dependencies.** [Dashboard requirements](../backend/requirements-api.txt) pin `dhanhq==2.0.2` and include FastAPI, Pydantic settings, SQLAlchemy, cryptography, httpx, tzdata, websockets and yfinance. [Full requirements](../backend/requirements.txt) add pandas, requests and analysis dependencies. TradeX constructs `dhanhq(client, token)` in its pinned SDK. Dhan's newer examples use `DhanContext`. Verify the installed interface before adapting examples. Process clients read `DHAN_CLIENT_ID` and `DHAN_ACCESS_TOKEN`, while the ZIP helper uses `DHAN_TOKEN`. Never copy one account's process credentials into another user's desk.

### Using the existing desk adapter offline

From the backend Python environment, inject a fake SDK and stub symbol resolution to avoid both authenticated requests and the public CSV download. The returned payload is the SDK's unwrapped data.

```python
from unittest.mock import Mock, patch
from modules.M4_execution.gateways.desk_broker import DhanBroker

broker = DhanBroker()
broker.sdk = Mock(NSE="NSE_EQ")
broker.sdk.intraday_minute_data.return_value = {
    "status": "success",
    "data": {"timestamp": [], "open": [], "high": [], "low": [], "close": [], "volume": []},
}
with patch.object(broker, "resolve", return_value="14366"):
    bars = broker.history("IDEA", "2026-11-10", "2026-11-11")
broker.sdk.intraday_minute_data.assert_called_once_with(
    "14366", "NSE_EQ", "EQUITY", "2026-11-10", "2026-11-11", 1
)
assert bars["timestamp"] == []
```

## Python service usage

From backend, use the current authenticated desk. These are explicit reads. Keep all examples mocked in development.

```python
from datetime import date
from modules.M4_execution.gateways.dhan_service import search
matches = search("marketfeed POST")
def research_snapshot(desk):
    return desk.market.history.read("TCS", date(2026, 11, 9), date(2026, 11, 13),
                                    5, mode="AUTO", exchange="NSE", refresh=False)
def last_price(desk, security_id):
    return desk.market.broker.api.read("getLTP", body={"NSE_EQ": [int(security_id)]}, refresh=True)
```

[Operations](../backend/modules/M4_execution/gateways/operations.json) indexes 71 contracts. [DhanAPI.read](../backend/modules/M4_execution/gateways/dhan_service.py) accepts an allowlisted ID and optional path, query, body and refresh keywords. Each instance must belong to one account. It returns parsed JSON. Use refresh=True for current risk checks. Generic reads support the contracts marked **Read adapter** without dedicated UI or live verification. Dedicated order paths retain their own safeguards. Other mutations, broker feeds and webhook receivers remain reference-only. Local workspace streaming is separate.

## Service design

**Service boundaries.** Reuse the existing boundaries above. Route desk, scanner, analysis, execution and monitoring consumers through a shared backend interface. Keep the HTTP registry below as the contract index. Expose typed, allowlisted methods to consumers, never a user-controlled SDK method or URL.

| Responsibility | Inputs and dependencies | Result |
|---|---|---|
| Credential manager | Account, token origin and version, secure store, clock, per-account lock | Active session for transport or a sanitized authorization failure |
| Request transport | Operation ID, validated parameters, account session, entitlement and rate budgets, timeout | Status, parsed body or typed failure with safe diagnostic ID |
| Instruments and selection | Cached CSV, exchange, segment, symbol or ISIN, optional expiry and strike | Unique security mapping, ranked candidates, provenance |
| Market and history | Explicit user action, mapping, dates, interval, provider choice, request cache | Normalized records, provider, fetch time, coverage and gaps |
| Trading and order management | Explicit authorization, account controls, fresh broker inputs, durable intent, Dhan-only transport | Acknowledgment, reconciled orders, fills and unresolved outcomes |
| Portfolio and risk | Broker books, funds, margin estimates, limits and authorized controls | Exposure, available funds and risk decisions |
| Event handling | Opt-in feed subscriptions or configured postback inbox, packet validation | Deduplicated events awaiting reconciliation |

### Authentication and renewal

[Authentication guide](https://docs.dhanhq.co/api/v2/authentication) · [Renewal](https://docs.dhanhq.co/api/v2/authentication/renew-token) · [Generation](https://docs.dhanhq.co/api/v2/authentication/generate-token)

Dhan Web issues a 24-hour access token under Profile → Trading & Data APIs. Send the raw token as `access-token`. Quotes and option-chain requests also need `client-id`. An additional guide route for future, explicitly requested validation is `GET https://api.dhan.co/v2/profile` with `access-token` and no body. The guide provides no stable response schema for this additional route. A successful account check does not prove data subscription.

**Credential lifecycle.** The desk runs one scheduler per linked account under its single-worker guard. It uses a thread lock, database row lock and token fingerprint. Existing links of unknown origin require re-verification. For environment setup set DHAN_OWNER_USERNAME, DHAN_CLIENT_ID, DHAN_ACCESS_TOKEN and DHAN_WEB_TOKEN=true for an eligible Web token, then select Verify server credentials in Settings. Keep CREDENTIALS_KEY stable and private. Optional generation requires DHAN_ALLOW_TOTP=true, matching client ID, DHAN_PIN and DHAN_TOTP_SECRET from protected server configuration. Failures block linked execution and appear on manual snapshot refresh or an active workspace stream. No push notification or automatic retry. Separate processes must link their own session. The following rules describe the required lifecycle.

1. Keep secrets server-side in a secrets manager or encrypted storage. Inject bootstrap values and encryption keys through protected environment configuration such as `CREDENTIALS_KEY`. Store token origin, account, version, broker expiry, last success and failure state securely. Use an aware clock. An unverified JWT `exp` is a scheduling hint only. Resolve offset-free expiry values against a verified broker time convention. Unknown expiry or origin requires resolution before automation.
2. At startup inspect saved metadata locally. For an eligible active Dhan Web token schedule one wake-up near expiry minus two hours. If already inside the window after downtime, handle it immediately. Do not fetch the profile, portfolio or market data to check the clock.
3. Under a per-account lock shared across workers, reload the credential version, eligibility and expiry. Skip when another worker already rotated it. Call `GET https://api.dhan.co/v2/RenewToken` once with `access-token` and `dhanClientId` while still valid. A success supplies `accessToken` and `expiryTime` for the new 24-hour term. Treat this GET as a write.
4. Never renew an expired token. Only when the account has TOTP enabled, explicit authorization and broker permission for this flow, use `POST https://auth.dhan.co/app/generateAccessToken` with query keys `dhanClientId`, `pin` and current `totp`. Never transmit the TOTP seed. Require interactive login when authorization, PIN, approved second factor or eligibility is missing. Respect issuance cooldowns. Never bypass 2FA or guess a code.
5. Validate identity and result, atomically replace the encrypted token and expiry, record success, invalidate old SDK sessions and propagate the new version to desk, workers, M2 and M4 before their next authorized call. Rotation must never start a feed, fetch prices, grant trading consent or replay orders.
6. On rejection, uncertain outcome or storage failure, block live execution and notify the owner. Show status, expiry with timezone, last successful renewal and a sanitized error with recovery action. No silent retry loop. Keep independent Yahoo research available. Suppress sensitive query strings, headers, redirects, socket URLs, PINs, tokens, TOTP values and secrets in traces, errors, UI state, screenshots and Git.

**Consent and IP.** Individual apps register a redirect URL and use `app_id` and `app_secret`. Generate `consentAppId`, open the browser login, bind the callback to the originating session, then exchange `tokenId` on the server. The guide gives 12 months for the key pair, 25 consent IDs per day and one active token at a time. Partners use `partner_id`, `partner_secret` and `consentId`. Do not assume these tokens qualify for Web renewal. For order placement, modification and cancellation, including Super Orders, verify the user's unique whitelisted static egress IP. Check `PRIMARY` or `SECONDARY` and the next permitted change date before changing anything. Dhan describes a seven-day lock subject to exchange rules. Order and trade reads are separate.

### Manual refresh and caching

**Manual policy, including market hours.**

- Fetch only for an explicit Fetch, Refresh, Search or requested analysis. Limit work to that action. Prefer local symbol search and reuse existing inputs. No scheduled calls, polling, speculative requests, automatic SDK retries, background revalidation or refresh on startup, reload, navigation, focus, tab switch or rerender. The credential lifecycle above is the sole scheduled exception.
- Cache successful results by owner/account, operation, requested mode, exchange, instrument, interval, range, adjustment and normalized parameters. Keep actual provider metadata and isolate strict modes. Never key by a raw credential. Share a single in-flight result for identical authorized reads, including simultaneous refresh clicks. Release the lock on success, error or cancellation. Keep account data isolated on logout or account changes.
- Reuse cached values until manual refresh. Age may mark data stale but cannot initiate I/O. Show actual provider and **last successful fetch** with timezone separately from last candle time and latest attempt. Preserve previous data with a visible stale/error state on failure. Block time-sensitive execution on stale or incomplete inputs.
- A stream needs an explicit Start. Stop, disconnect, logout or authorization failure ends it. Require an explicit restart. A postback is inbound and does not authorize another fetch. A user-approved order action may perform its required checks and reconciliation within that action. Unresolved outcomes await explicit reconciliation, never timer-based polling or resubmission.

## Stock selection and instruments

Saved desk profiles can opt into scheduled scanner reads. News uses external publisher headlines independently of M4. Affordability uses NSE paper cash only. Optional maxSpreadPct and minEps filters call M4 DhanBroker.cash_spreads (one refreshed getQuote batch) and cash_eps (fetchFundamentalData CO per Dhan equity, cached until refresh). Missing inputs fail the requested automatic filter. No new execution permissions.

The [instrument guide](https://docs.dhanhq.co/api/v2/instruments) adds four public CSV GET resources outside the 71 operations. No body. Download on explicit request and index locally.

| URL | Relevant columns and use | TradeX |
|---|---|---|
| `https://images.dhan.co/api-data/api-scrip-master.csv` | `SEM_EXM_EXCH_ID`, `SEM_SEGMENT`, `SEM_TRADING_SYMBOL`, `SEM_SMST_SECURITY_ID` | NSE cash resolver and local M1 file |
| `https://images.dhan.co/api-data/api-scrip-master-detailed.csv` | `EXCH_ID`, `SEGMENT`, `SECURITY_ID`, `ISIN` and contract information | Future richer mapping |
| `https://api.dhan.co/v2/instrument/{exchangeSegment}` | Required segment such as `NSE_EQ`, detailed rows for that segment | Future |
| `https://api-global-stocks.dhan.co/api-data/us-stock-scrip-master.csv` | `SCRIP_CODE`, `SYMBOL`, `FRACTION` | Future US mapping |

Search names, symbols and ISINs locally. Require an unambiguous exchange, segment and security ID, retaining IDs as strings except where a contract needs integers. Match expiry, strike, option side and instrument type for derivatives. Check lot, tick size, series, validity and freeze quantity before an order. A missing or ambiguous mapping blocks execution. M1 can return a NIFTY 50 analysis candidate without a Dhan ID when no master is present. No standalone symbol-search or general screener HTTP operation appears in the 71.

For screening, filter the selected universe and rank comparable instruments on the same timestamp and provider. `fetchMarketMovers` supports `PRICE_GAINERS` and `PRICE_LOSERS` for equities, `OI_GAINERS`, `OI_LOSERS` and `TOP_VOLUME` for futures/options, plus `HIGHEST_OI` for options. Keep each request within one instrument group. `fetchFundamentalData` selects company overview `CO`, ratios `RATIOS` and shareholding `SHP`. `fetchNewsHeadline` accepts categories and optional universe or stock filters.

[Analytics identifiers](https://docs.dhanhq.co/api/v2/annexure) for `fetchTechnicalData` use `timeframe` values `1`, `5`, `15` or `D` for NSE equities or indices. Select `SMA_` or `EMA_` with periods 5, 10, 20, 50, 100 or 200, `RSI_14`, `MACD_HIST`, `STOCH`, `STOCHRSI_14`, `ATR_14`, `ADX_14`, `UO`, `ROC`, `WILLR` or `PIVOT_CLASSIC`, `PIVOT_FIBONACCI`, `PIVOT_CAMARILLA`. Local TradeX studies include EMA, SMA, RSI, MACD, ATR, bands and VWAP. Preserve period, warm-up, session and adjustment metadata. Local formulas and Dhan values can differ.

## Historical data and provider selection

**Dhan wire contract.** Quotes take arrays of numeric security IDs by segment, for example `{"NSE_EQ":[14366]}`. Index the result by `data["NSE_EQ"]["14366"]`. LTP returns `last_price`, OHLC adds session prices and full quotes include five levels of depth. `getExpiryList` returns available dates. For a specific chain supply `UnderlyingScrip`, `UnderlyingSeg` and active `Expiry`. Read `data.oc` by strike string, then `ce` and `pe` separately for price, volume, OI, IV and Greeks. Never treat a missing leg as zero.

| Data | Range and parameters | Response and constraints |
|---|---|---|
| Daily | `/charts/historical`, `securityId`, `exchangeSegment`, `instrument`, `fromDate` and exclusive `toDate` as YYYY-MM-DD. History from inception where available. | Parallel OHLCV and epoch `timestamp` arrays. `expiryCode` applies to derivatives, `oi` requests open interest. |
| Intraday | `/charts/intraday`, same identity and dates plus `interval` in **1m, 5m, 15m, 25m, 60m**. Active instruments, up to five years and at most 90 days per request. | Parallel arrays with optional `open_interest`. Request only the needed windows within the user action. Validate boundaries and trim to the requested range. The daily exclusive-end rule is explicit, the intraday page is less specific. |
| Expired options | `/charts/rollingoption`, `NSE_FNO` or `BSE_FNO`, `OPTIDX` or `OPTSTK`, `WEEK` or `MONTH`, `CALL` or `PUT`, same interval choices. Up to five years. | `data.ce` or `data.pe` arrays with selected `requiredData`, including IV, OI, spot and strike. ATM through ±10 for near-expiry index options, otherwise through ±3 per page. Relative strikes can roll to different contracts. |

**Conflicts to resolve before integration.** The [rolling page](https://docs.dhanhq.co/api/v2/expired-options-data/get-expired-options-data) says one day per call and expiry codes 1/2/3 for near/next/far. OpenAPI describes 30 days and 0/1/2. Limit requests to one day and confirm contract selection before using results. Examples stringify intraday `interval` and `oi` where OpenAPI uses integer and boolean. Rolling OpenAPI uses string `interval` and integer `securityId` and `expiryCode`. The fixtures preserve the example encodings. Verify the chosen serializer and never silently try alternative payloads.

### Provider policy

| Requested mode | First provider | Explicit Dhan authentication or subscription denial | Visible result |
|---|---|---|---|
| `AUTO` (default) | Dhan | Within the same user request, use yfinance for supported historical data. No second click or background job. | Actual provider and time. If Yahoo also fails show both sanitized causes. |
| `DHAN` | Dhan | Return the original safe Dhan error unchanged. Zero Yahoo calls. | Dhan or its error |
| `YAHOO_FINANCE` | Yahoo via yfinance | Skip all Dhan checks, symbol downloads, calls and token dependencies for this request. | Yahoo Finance or its error |

The existing desk message is `Dhan candle read denied. Check the token and market data subscription.` Classify equivalent denials at the Dhan history adapter using broker codes or verified authentication/entitlement failures, including 401 or a relevant 403. Never use an application permission denial to bypass access controls. Invalid symbols, empty sessions, malformed data, timeouts, 429s and server errors are separate failures. Do not silently switch on these. The fallback is for history only. Yahoo cannot satisfy account, margin, order, reconciliation or authorization checks. Never substitute an equity for an expired option.

**Normalization contract**

1. Resolve a verified exchange ticker. NSE cash maps to `SYMBOL.NS` and BSE cash to `SYMBOL.BO`. Use exchange-specific identifiers where names differ. Avoid double suffixes. Map indices separately. Do not append suffixes to Dhan numeric IDs or derivative descriptions.
2. Use a half-open internal range and state its timezone. [yfinance.download](https://ranaroussi.github.io/yfinance/reference/api/yfinance.download.html) uses inclusive start and exclusive end. Request unadjusted OHLCV explicitly with `auto_adjust=False`. Handle single and multi-level ticker columns. Its documented intraday window is the most recent 60 days, with potentially tighter one-minute availability. Validate returned coverage. Splitting requests cannot recover unavailable history.
3. Use native `1d`, `1m`, `5m`, `15m` and `60m` where supported. Yahoo has no native `25m`. Either reject it clearly or aggregate five contiguous complete 5m candles per 25m bucket, anchored to the exchange session open (09:15 IST for normal NSE cash), using first open, maximum high, minimum low, last close and summed volume. Never cross a session break or emit an incomplete bucket. Identify resampled data.
4. Check Dhan array lengths before pairing by index. Convert epoch seconds from UTC to `Asia/Kolkata`. Convert timezone-aware Yahoo indices to the same zone. Resolve naive daily dates as exchange session dates. Reject ambiguous intraday timestamps. Emit ordered `time` (Unix seconds for the desk), `open`, `high`, `low`, `close` and `volume`. Keep optional OI separate. Display exchange-local times.
5. Reject non-finite values, impossible OHLC, negative volume and conflicting duplicate timestamps. Remove identical chunk overlaps. Exclude unfinished candles, report missing intervals and partial ranges, and never pad, interpolate, forward-fill or substitute DEMO data. Return requested mode, actual source, symbol, interval, coverage, fetch time and safe fallback reason with the result.

## Orders, portfolio and risk

The sequence below is an integration contract. Only the steps marked implemented or partial in the registry have corresponding broker calls in TradeX. All examples are offline.

1. **Authorize and preflight.** Require the correct account, explicit live authority, current credentials, static IP, enabled product, session, limits, fresh data and reconciled books. Holdings describe demat inventory and positions describe exposure. Avoid double-counting. For delivery sales requiring eDIS, obtain the broker form and let the user authorize through CDSL. Never collect a T-PIN. Check the ISIN inquiry before proceeding.
2. **Check funds and margin.** Read domestic `availabelBalance` (broker spelling) or the supported `availableBalance` variant, plus utilization. Compare `totalMargin`, charges, `insufficientBalance` and a buffer. Multi-margin can include positions and pending orders. Estimates reserve no funds. Missing values are unknown.
3. **Build one explicit intent.** Choose `BUY` or `SELL`, valid quantity, exchange and security. Use `CNC` for delivery, `INTRADAY` for intraday, `MARGIN` for eligible carry-forward derivatives or `MTF` when enabled. Use `DAY` or `IOC` where supported. For AMO set `afterMarketOrder` and valid `amoTime` from `PRE_OPEN`, `OPEN`, `OPEN_30`, `OPEN_60`. Check product and session eligibility first.
4. **Submit once and reconcile.** Persist a unique `correlationId` of at most 30 characters before a standard order. Acknowledgment gives an order ID and status. A correlation ID enables lookup without guaranteeing deduplication. After timeout, uncertain acceptance or token failure, freeze resubmission. Reconcile by correlation ID, order ID and fills. Check remaining quantity before authorized modification or cancellation and account for racing partial fills. Never blindly retry a write.
5. **Verify outcomes.** Track `TRANSIT`, `PENDING`, `PART_TRADED`, `TRADED`, `REJECTED`, `CANCELLED` and `EXPIRED`. Use cumulative filled quantity and execution identifiers. Reconcile the daily trade book against historical pages starting at 0 and cash movements against the ledger. Deduplicate executions across pages. Keep US status, USD estimates, fractional eligibility, funds, orders, holdings and trade history separate.

| Order type | Price fields | Existing call coverage |
|---|---|---|
| `MARKET` | Market execution, price 0 in the example | M4 market helper |
| `LIMIT` | `price` sets the limit | Command path supports a narrow IOC case |
| `STOP_LOSS` | `triggerPrice` and limit `price` | Future |
| `STOP_LOSS_MARKET` | `triggerPrice`, market execution when triggered | M4 stop helper |

**Advanced orders.** Slicing can return multiple child orders for quantities above freeze limits. Reconcile each ID. Super Orders link `ENTRY_LEG`, `TARGET_LEG` and `STOP_LOSS_LEG` with `targetPrice`, `stopLossPrice` and `trailingJump`. Entry modification is limited to pending or part-traded states. After entry trades, check the remaining legs, including `TRIGGERED` and `CLOSED` states. Conditional orders store an alert before triggering. Direct multi-orders use `sequence`. Both support up to 15 orders. Inspect each result independently.

For a trigger, use `condition.timeFrame` (`DAY`, `ONE_MIN`, `FIVE_MIN`, `FIFTEEN_MIN`), `operator`, `expDate` and the page's `ONCE` frequency. OpenAPI also lists `ALWAYS`, which needs confirmation. `PRICE_WITH_VALUE` needs `comparingValue`. Technical comparisons need `indicatorName` plus `comparingValue` for `TECHNICAL_WITH_VALUE`, `comparingIndicatorName` for `TECHNICAL_WITH_INDICATOR` or no second indicator for `TECHNICAL_WITH_CLOSE`. Use the conditional annexure for RSI, moving averages, Bollinger bands, stochastic and MACD names. Its enum differs from analytics.

**Account-wide controls.** Verify exposure after converting product. `DELETE /positions` is a mass exit affecting all open positions and cancelling open orders. Require specific authorization. P&L exits use rupee thresholds, product scope and an optional kill switch. Verify the configuration and session-end reset. Close positions and clear pending orders before activating the kill switch for the trading day. Use `killSwitchStatus` in the query for `ACTIVATE` or `DEACTIVATE`. A local paper risk control cannot confirm broker state.

## WebSockets and postbacks

**Future integrations.** Six broker WebSocket services and one inbound webhook are outside the HTTP count. Keep them off by default. Templates use placeholders for a personal account. Keep connection construction and credentials on the server. Never log a resolved URL.

| Feed and URL | JSON subscription and data |
|---|---|
| [Market](https://docs.dhanhq.co/api/v2/live-market-feed) · `wss://api-feed.dhan.co?version=2&token={JWT}&clientId={id}&authType=2` | Subscribe/unsubscribe pairs 15/16 ticker, 17/18 quote, 21/22 full. Disconnect 12. Binary codes 1 index, 2 ticker, 4 quote, 5 OI, 6 previous close, 7 market status, 8 full, 50 disconnect. |
| [Closing auction](https://docs.dhanhq.co/api/v2/cas-live-feed) · `wss://api-feed.dhan.co?version=2&token={JWT}&clientId={id}&authType=2` | 23/24, disconnect 12. CAS instrument packet 128 bytes with indicative equilibrium price, book, imbalance and reference. Index close packet 33 bytes, length first. |
| [20 levels](https://docs.dhanhq.co/api/v2/20-level-market-depth) · `wss://depth-api-feed.dhan.co/twentydepth?token={JWT}&clientId={id}&authType=2` | 23/25. Up to 50 NSE equity or derivative IDs per connection. Side 41 bid or 51 ask. |
| [200 levels](https://docs.dhanhq.co/api/v2/full-market-depth) · `wss://full-depth-api.dhan.co/twohundreddepth?token={JWT}&clientId={id}&authType=2` | 23/25. One NSE equity or derivative ID per connection. Subscribe with a flat object. The unsubscribe example uses a list. |
| [US stocks](https://docs.dhanhq.co/api/v2/global-stocks/data-apis/broadcast-websocket) · `wss://global-stocks-api-feed.dhan.co/?clientId={id}&token={JWT}&authType=2&version=2` | Lower camel case, `INX_EQ`. 15/16 trades, 17/18 OHLC, disconnect 12. Responses 1 trade, 3 OHLC, 29 session, 32 prior close, 33 circuits, 36 yearly range, 50 error. |
| [Order updates](https://docs.dhanhq.co/api/v2/order-update) · `wss://api-order-update.dhan.co` | Login message 42. JSON `Type=order_alert` with `Data.OrderNo` and `Data.Status`. Account-wide updates may include other platforms. |

Example JSON text messages, one per line, for market, 200-level depth, US, self order login and partner order login respectively. CAS and 20-level use the first envelope with code 23. Depth pages also list 41 for connect and 11 for disconnect.

```jsonl
{"RequestCode":15,"InstrumentCount":1,"InstrumentList":[{"ExchangeSegment":"NSE_EQ","SecurityId":"1333"}]}
{"RequestCode":23,"ExchangeSegment":"NSE_EQ","SecurityId":"1333"}
{"requestCode":15,"instrumentCount":1,"instrumentList":[{"exchangeSegment":"INX_EQ","securityId":"10003455"}]}
{"LoginReq":{"MsgCode":42,"ClientId":"<id>","Token":"<token>"},"UserType":"SELF"}
{"LoginReq":{"MsgCode":42,"ClientId":"<partner>"},"UserType":"PARTNER","Secret":"<secret>"}
```

The ZIP's `streams.py` provides `subscribe(kind, sid, segment, code)`, `packets(kind, frame)` and `events(kind, sid=None, segment="NSE_EQ", code=None)`. Iterating `events` opens a live connection. Use recorded packets in tests. Split stacked little-endian packets by validated length before decoding. Market header `<BHBi` contains code, length, segment and ID. Depth `<HBBiI` contains length, side, segment, ID and sequence (20) or row count (200), then `<dII` price, quantity and order count per row. US `<BiiBB` carries segment 14, repeated ID, length and code. Preserve unknown codes for safe diagnosis. Reject truncation and never infer missing prices.

Market and US feeds each describe five connections, 5,000 subscriptions per connection and 100 per message. US trade and OHLC subscriptions count separately. Handle ping/pong while explicitly connected (typically 10-second ping, 40-second timeout). Mark data stale on disconnect. Avoid automatic reconnects and repeated invalid login attempts.

**[Postback](https://docs.dhanhq.co/api/v2/postback).** Register a public HTTPS callback during token setup. Dhan sends JSON by POST to the configured receiver, scoped to the originating token for personal use. `POST /dhan` is the ZIP receiver example. It checks `dhanClientId`, `orderId` and `orderStatus`, stores canonical JSON once in SQLite and returns 204 after commit. This is sample behavior. The page gives no signature or retry guarantee. Require TLS, request limits, protected storage and deduplication. Treat events as untrusted, tolerate out-of-order updates, and reconcile through authenticated REST on an authorized action before relying on them. Never place an order from an incoming event.

```json
{"dhanClientId":"<id>","orderId":"<order>","correlationId":"<intent>","orderStatus":"PENDING","quantity":1}
```

## Rate limits and errors

Apply the [published limits](https://docs.dhanhq.co/api/v2/rate-limits) together. Share budgets across consumers and workers for the same broker identity. Batch compatible requests, merge identical reads and prevent excess work before dispatch. Current local throttles do not provide a global budget.

| Category | Limit | Additional constraint |
|---|---|---|
| Orders | 10 requests/second | 7,000/day |
| Data | 5/second | 100,000/day |
| LTP, OHLC and full quote together | 1/second | 1,000 instruments/request |
| Option chain | 1 per 3 seconds per underlying and expiry | One scrip per request and 10 distinct underlyings per rolling 8 seconds |
| Non-trading | 20/second | No additional minute, hour or daily cap listed |

Check HTTP status, content type and body, including `status`, `errorType`, `errorCode`, `errorMessage`, nested data errors and SDK `remarks`. Sanitize failures before reporting them. Example failure envelope follows.

```json
{"status":"failure","errorType":"RATE_LIMIT_ERROR","errorCode":"RL001","errorMessage":"Request limit reached"}
```

| [Annexure](https://docs.dhanhq.co/api/v2/annexure) or HTTP signal | Handling |
|---|---|
| 401, `DH-901`, 807–810 | Expired token, failed authentication, invalid token or invalid client ID. Check account binding. Apply the history-only provider policy where appropriate. |
| Relevant 403, `DH-902`, 806 | Verify subscription and permissions. Do not assume an order failure authorizes historical fallback. |
| `DH-903` | Check account and enabled segments. |
| 429, `DH-904`, `RL001`, 805 | Respect `Retry-After` and show when the next manual attempt is possible. Reduce requests or connections. |
| `DH-905`, 804, 811–814 | Validate field names, types, batch size, expiry, dates, security ID and request body. |
| `DH-906` | Preserve a sanitized order rejection and reconcile status. |
| `DH-907` | Check parameters, range and data availability. An empty response does not prove a denial. |
| `DH-908`, 800, `DH-909`, `DH-910`, timeout or invalid body | Server, transport or unknown issue. Preserve the last valid snapshot and flag uncertainty. Reconcile ambiguous writes before further action. |

## Offline checks

The supplied **Dhan-Cursor.zip** is a separate reference kit for Python 3.11+. `Guide.md` supplies workflows, `examples.json` supplies fixtures and `fields.json` indexes the available page tables. `client.py` uses requests, `streams.py` uses websockets, `receiver.py` uses FastAPI and SQLite, and `workflow.py` demonstrates quote → funds → margin → order → status → trades. Its price cap and example values are illustrative. `requirements.txt` lists requests 2.32–<3, websockets 14–<17, FastAPI 0.115–<1 and uvicorn 0.30–<1. `check.py` illustrates mocked HTTP, packet and inbox checks. None of these files is installed by this document.

With the extracted kit on the Python import path, `call(name, *, path=None, query=None, body=None, mode="offline", headers=None)` returns a copy of a fixed fixture by default. Path and query key sets must match. Offline mode does not validate business rules or simulate fills. The ZIP also supports real HTTP and uses a separate `DHAN_SANDBOX_TOKEN` for sandbox requests. Keep all examples offline. The public sandbox base is `https://sandbox.dhan.co/v2` for [listed operations](https://docs.dhanhq.co/api/v2/sandbox) only. Do not switch environments on failure.

```python
from datetime import datetime, timezone
from unittest.mock import patch
from zoneinfo import ZoneInfo
from client import call
from workflow import replay

with patch("requests.request", side_effect=AssertionError("offline only")):
    daily = call("getDailyHistorical", mode="offline", body={
        "securityId": "14366", "exchangeSegment": "NSE_EQ",
        "instrument": "EQUITY", "fromDate": "2026-11-10", "toDate": "2026-11-13"
    })
    ist = ZoneInfo("Asia/Kolkata")
    closes = [(datetime.fromtimestamp(t, timezone.utc).astimezone(ist), c)
              for t, c in zip(daily["timestamp"], daily["close"], strict=True)]
    assert replay()["ack"]["orderStatus"] == "PENDING"
```

**Regression checklist.** See [mocked service tests](../tests/backend/test_dhan_service.py). Verify exact headers, bodies, URLs, errors and zero sends for disallowed orders. Cover all three provider modes, equivalent denials, Yahoo limitations, gaps and duplicate bars, IST boundaries and source labels. Count calls across startup, navigation, rerender, cache hits, simultaneous refreshes and failed refreshes. Check opt-in streams, disconnects and repeated callbacks. Exercise early, due, expired, ineligible and concurrently renewed tokens, authorized TOTP recovery, redaction, locked-out trading after failure and no resubmission after unknown outcomes. This is a test plan. Existing relevant tests include [desk](../tests/backend/test_desk.py), [scanner](../tests/backend/test_scanner.py), [command](../tests/backend/test_command.py) and [M2 Dhan](../tests/backend/modules/M2_tradingagents/tests/test_dhan.py).

## HTTP registry

[Official v2 entry](https://dhanhq.co/docs/v2/) · [Developer portal](https://docs.dhanhq.co/api/v2) · [OpenAPI 3.1](https://docs.dhanhq.co/openapi/dhan-api-v2.yaml) · [Documentation export](https://docs.dhanhq.co/docs-export.md) · [Feature matrix](https://docs.dhanhq.co/api/v2/feature-matrix) · [Release notes](https://docs.dhanhq.co/api/v2/releases)

The export contains 165 documents, including **71 HTTP operation pages**. The verified OpenAPI file has 71 operation IDs. The kit contains 72 fixtures because it separates two eDIS forms. The profile check, CSV downloads, WebSockets and postback are additional guide resources. No broker request is necessary to maintain this catalog.

**How to read an entry.** Search for the exact operation ID, method, path, field or heading. Braced URL components are required and must be encoded individually. Use the path keys in the fixture even when the page labels them with hyphens. Header and query lists give the complete keys for the illustrated call. Supply `Accept: application/json` for JSON and `Content-Type: application/json` for JSON bodies. Never put broker credentials in client code. Browser logins follow a redirect instead of returning a JSON token.

- Each Python expression assumes `from client import call` from the kit and uses its offline default. Placeholder values, sample dates and prices have no execution authority. The response signature uses `{field: type}` notation. It describes the HTTP body shape from the fixture, before any SDK wrapping. Array notation shows one representative item. Types inferred from examples are illustrative. A null or empty sample does not establish a contract.
- Required body fields combine page and schema requirements, with extra schema names shown separately. `[0]` identifies every array item. Optional or unmarked fields may be necessary for a particular product or order type. Page field types and OpenAPI can disagree. Review the exceptions below before binding a model.
- Trading access includes account and order features. Data covers quotes, history, chains, company information, market/US feeds and 20-level depth. Pro adds technical data, movers, news, CAS and 200-level depth. Confirm account entitlements before use. Sandbox labels reflect the kit's allowlist.

### Contract differences

| Operation | What to check before using it |
|---|---|
| `generateEdisForm` | The [page](https://docs.dhanhq.co/api/v2/edis/generate-edis-form) and sandbox use `/edis/bulkform` with an ISIN array. OpenAPI uses `/edis/form` with scalar `isin` and `qty`. The extra fixture `singleEdisSpec` belongs to this one entry. Confirm support before use. Never try both writes. |
| `placeOrder` and `sliceOrder` | Supply both `dhanClientId` and `securityId` even where a required flag is absent. Slicing marks `price` required. |
| `convertPosition` | OpenAPI requires `tradingSymbol` in addition to the page example. |
| `calculateMultiMargin` | The page uses `dhanClientId`, `scripList`, `includePosition` and `includeOrder` with string flags in the example. The schema uses `scripts`, `includePosition` and `includeOrders` with boolean flags. Verify the correct contract. |
| `configurePnlExit` and `modifyGlobalStockOrder` | The exit example uses numeric amounts and a client ID while the schema uses string amounts. Global modification shows `legName` on the page versus `legNo` in the schema. |
| `cancelOrder`, `cancelSuperOrderLeg` and `exitAllPositions` | Examples, descriptions and schemas differ on 200/202 and empty bodies. Accept the documented success variants, parse JSON only when present and verify broker state. |
| History and triggers | See [candle types and rolling expiry codes](#historical-data-and-provider-selection) and [conditional frequency](#orders-portfolio-and-risk). |

### Operation index

| Module | Operations | Search by operation ID |
|---|---:|---|
| [Authentication](#authentication) | 11 | [generateAccessToken](#generateaccesstoken), [renewToken](#renewtoken), [apiKeyGenerateConsent](#apikeygenerateconsent), [apiKeyBrowserLogin](#apikeybrowserlogin), [apiKeyConsumeConsent](#apikeyconsumeconsent), [partnerGenerateConsent](#partnergenerateconsent), [partnerBrowserLogin](#partnerbrowserlogin), [partnerConsumeConsent](#partnerconsumeconsent), [setIP](#setip), [modifyIP](#modifyip), [getIP](#getip) |
| [Orders](#orders) | 9 | [placeOrder](#placeorder), [getOrders](#getorders), [getOrderById](#getorderbyid), [modifyOrder](#modifyorder), [cancelOrder](#cancelorder), [sliceOrder](#sliceorder), [getOrderByCorrelationId](#getorderbycorrelationid), [getTrades](#gettrades), [getTradesByOrderId](#gettradesbyorderid) |
| [Super Order](#super-order) | 4 | [placeSuperOrder](#placesuperorder), [getSuperOrders](#getsuperorders), [modifySuperOrder](#modifysuperorder), [cancelSuperOrderLeg](#cancelsuperorderleg) |
| [Portfolio](#portfolio) | 4 | [getHoldings](#getholdings), [getPositions](#getpositions), [exitAllPositions](#exitallpositions), [convertPosition](#convertposition) |
| [Funds](#funds) | 3 | [getFundLimits](#getfundlimits), [calculateMargin](#calculatemargin), [calculateMultiMargin](#calculatemultimargin) |
| [Market Quote](#market-quote) | 3 | [getLTP](#getltp), [getOHLC](#getohlc), [getQuote](#getquote) |
| [Historical Data](#historical-data) | 2 | [getDailyHistorical](#getdailyhistorical), [getIntradayHistorical](#getintradayhistorical) |
| [Option Chain](#option-chain) | 2 | [getOptionChain](#getoptionchain), [getExpiryList](#getexpirylist) |
| [Market Analytics](#market-analytics) | 4 | [fetchTechnicalData](#fetchtechnicaldata), [fetchFundamentalData](#fetchfundamentaldata), [fetchMarketMovers](#fetchmarketmovers), [fetchNewsHeadline](#fetchnewsheadline) |
| [Conditional and Multi Order](#conditional-and-multi-order) | 6 | [placeConditionalTrigger](#placeconditionaltrigger), [getAllConditionalTriggers](#getallconditionaltriggers), [placeMultiOrder](#placemultiorder), [getConditionalTriggerById](#getconditionaltriggerbyid), [modifyConditionalTrigger](#modifyconditionaltrigger), [deleteConditionalTrigger](#deleteconditionaltrigger) |
| [EDIS](#edis) | 3 | [generateTpin](#generatetpin), [generateEdisForm](#generateedisform), [edisInquiry](#edisinquiry) |
| [Trader's Control](#traders-control) | 5 | [manageKillSwitch](#managekillswitch), [getKillSwitchStatus](#getkillswitchstatus), [configurePnlExit](#configurepnlexit), [stopPnlExit](#stoppnlexit), [getPnlExit](#getpnlexit) |
| [Statement](#statement) | 2 | [getLedgerReport](#getledgerreport), [getTradeHistory](#gettradehistory) |
| [Expired Options Data](#expired-options-data) | 1 | [getExpiredOptionsData](#getexpiredoptionsdata) |
| [Global Stocks](#global-stocks) | 12 | [getGlobalStockOrders](#getglobalstockorders), [placeGlobalStockOrder](#placeglobalstockorder), [getGlobalStockOrderById](#getglobalstockorderbyid), [modifyGlobalStockOrder](#modifyglobalstockorder), [cancelGlobalStockOrder](#cancelglobalstockorder), [globalStockTransEstimate](#globalstocktransestimate), [globalStockMarginCalculator](#globalstockmargincalculator), [getGlobalStockTrades](#getglobalstocktrades), [getGlobalStockTradesByScrip](#getglobalstocktradesbyscrip), [getGlobalStockMarketStatus](#getglobalstockmarketstatus), [getGlobalStockHoldings](#getglobalstockholdings), [getGlobalStockFundLimit](#getglobalstockfundlimit) |

All 71 operations are searchable. 39 are allowlisted in the general read adapter. Dedicated integrations are labelled separately.

### Authentication

#### generateAccessToken

**Generate Token** · **Future** · Outside sandbox list

`POST https://auth.dhan.co/app/generateAccessToken`

- **Headers** None specific
- **Required query** `dhanClientId`, `pin`, `totp`
- **Body** None
- Query values are sensitive even for POST. Disable URL logging.

```python
call("generateAccessToken", query={'dhanClientId': '<dhanClientId>', 'pin': '<pin>', 'totp': '<totp>'})
```

**HTTP 200** `{dhanClientId: string, dhanClientName: string, dhanClientUcc: string, givenPowerOfAttorney: boolean, accessToken: string, expiryTime: string}`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Query | `dhanClientId` | string |
| Query | `pin` | string |
| Query | `totp` | string |
| Response | `dhanClientId` | string |
| Response | `dhanClientName` | string |
| Response | `dhanClientUcc` | string |
| Response | `givenPowerOfAttorney` | boolean |
| Response | `accessToken` | string |
| Response | `expiryTime` | string |

</details>

#### renewToken

**Renew Token** · **Partial** via Legacy renew_access_token only · Outside sandbox list

`GET https://api.dhan.co/v2/RenewToken`

- **Headers** `access-token`, `dhanClientId`
- **Body** None
- Use only an active Web token. This GET replaces a credential.

```python
call("renewToken")
```

**HTTP 200** `{dhanClientId: string, dhanClientName: string, dhanClientUcc: string, givenPowerOfAttorney: boolean, accessToken: string, expiryTime: string}`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Header | `dhanClientId` | string |
| Response | `dhanClientId` | string |
| Response | `dhanClientName` | string |
| Response | `dhanClientUcc` | string |
| Response | `givenPowerOfAttorney` | boolean |
| Response | `accessToken` | string |
| Response | `expiryTime` | string |

</details>

#### apiKeyGenerateConsent

**Generate Consent** · **Future** · Outside sandbox list

`POST https://auth.dhan.co/app/generate-consent`

- **Headers** `app_id`, `app_secret`
- **Required query** `client_id`
- **Body** None

```python
call("apiKeyGenerateConsent", query={'client_id': '<client_id>'})
```

**HTTP 200** `{consentAppId: string, consentAppStatus: string, status: string}`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Query | `client_id` | string |
| Header | `app_id` | string |
| Header | `app_secret` | string |
| Response | `consentAppId` | string |
| Response | `consentAppStatus` | string |
| Response | `status` | string |

</details>

#### apiKeyBrowserLogin

**Browser Based Login** · **Future** · Outside sandbox list

`GET https://auth.dhan.co/login/consentApp-login`

- **Headers** None specific
- **Required query** `consentAppId`
- **Body** None
- The browser returns tokenId to the registered callback.

```python
call("apiKeyBrowserLogin", query={'consentAppId': '<consentAppId>'})
```

**HTTP 302** `Location: <redirect>/?tokenId=<tokenId>`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Query | `consentAppId` | string |
| Response | `tokenId` | string |

</details>

#### apiKeyConsumeConsent

**Consume Consent** · **Future** · Outside sandbox list

`POST https://auth.dhan.co/app/consumeApp-consent`

- **Headers** `app_id`, `app_secret`
- **Required query** `tokenId`
- **Body** None

```python
call("apiKeyConsumeConsent", query={'tokenId': '<tokenId>'})
```

**HTTP 200** `{dhanClientId: string, dhanClientName: string, dhanClientUcc: string, givenPowerOfAttorney: boolean, accessToken: string, expiryTime: string}`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Query | `tokenId` | string |
| Header | `app_id` | string |
| Header | `app_secret` | string |
| Response | `dhanClientId` | string |
| Response | `dhanClientName` | string |
| Response | `dhanClientUcc` | string |
| Response | `givenPowerOfAttorney` | boolean |
| Response | `accessToken` | string |
| Response | `expiryTime` | string |

</details>

#### partnerGenerateConsent

**Generate Consent** · **Future** · Outside sandbox list

`POST https://auth.dhan.co/partner/generate-consent`

- **Headers** `partner_id`, `partner_secret`
- **Body** None

```python
call("partnerGenerateConsent")
```

**HTTP 200** `{consentId: string, consentStatus: string}`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Header | `partner_id` | string |
| Header | `partner_secret` | string |
| Response | `consentId` | string |
| Response | `consentStatus` | string |

</details>

#### partnerBrowserLogin

**Dhan Login on Browser for User** · **Future** · Outside sandbox list

`GET https://auth.dhan.co/consent-login`

- **Headers** None specific
- **Required query** `consentId`
- **Body** None
- The browser returns tokenId to the registered callback.

```python
call("partnerBrowserLogin", query={'consentId': '<consentId>'})
```

**HTTP 302** `Location: <redirect>/?tokenId=<tokenId>`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Query | `consentId` | string |
| Response | `tokenId` | string |

</details>

#### partnerConsumeConsent

**Consume Consent** · **Future** · Outside sandbox list

`POST https://auth.dhan.co/partner/consume-consent`

- **Headers** `partner_id`, `partner_secret`
- **Required query** `tokenId`
- **Body** None

```python
call("partnerConsumeConsent", query={'tokenId': '<tokenId>'})
```

**HTTP 200** `{dhanClientId: string, dhanClientName: string, dhanClientUcc: string, givenPowerOfAttorney: boolean, accessToken: string, expiryTime: string}`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Query | `tokenId` | string |
| Header | `partner_id` | string |
| Header | `partner_secret` | string |
| Response | `dhanClientId` | string |
| Response | `dhanClientName` | string |
| Response | `dhanClientUcc` | string |
| Response | `givenPowerOfAttorney` | boolean |
| Response | `accessToken` | string |
| Response | `expiryTime` | string |

</details>

#### setIP

**Set IP** · **Future** · Outside sandbox list

`POST https://api.dhan.co/v2/ip/setIP`

- **Headers** `access-token`
- **Required JSON on page** `dhanClientId`, `ip`, `ipFlag`
- Check current IP settings and the seven-day restriction before setup.

```python
call("setIP", body={'dhanClientId': '<your-client-id>', 'ip': '<your-static-ip>', 'ipFlag': 'PRIMARY'})
```

**HTTP 200** `{message: string, status: string}`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Body | `dhanClientId` | string |
| Body | `ip` | string |
| Body | `ipFlag` | enum / `PRIMARY`, `SECONDARY` |
| Response | `message` | string |
| Response | `status` | string |

</details>

#### modifyIP

**Modify IP** · **Future** · Outside sandbox list

`PUT https://api.dhan.co/v2/ip/modifyIP`

- **Headers** `access-token`
- **Required JSON on page** `dhanClientId`, `ip`, `ipFlag`
- Check the permitted modification date for the selected IP slot.

```python
call("modifyIP", body={'dhanClientId': '<your-client-id>', 'ip': '<your-static-ip>', 'ipFlag': 'PRIMARY'})
```

**HTTP 200** `{message: string, status: string}`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Body | `dhanClientId` | string |
| Body | `ip` | string |
| Body | `ipFlag` | enum / `PRIMARY`, `SECONDARY` |
| Response | `message` | string |
| Response | `status` | string |

</details>

#### getIP

**Get IP** · **Read adapter** · Outside sandbox list

`GET https://api.dhan.co/v2/ip/getIP`

- **Headers** `access-token`
- **Body** None
- Check the next permitted modification date before changing an address.

```python
call("getIP")
```

**HTTP 200** `{primaryIP: string, modifyDatePrimary: string}`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Response | `modifyDateSecondary` | string |
| Response | `secondaryIP` | string |
| Response | `modifyDatePrimary` | string |
| Response | `primaryIP` | string |

</details>

[Back to operation index](#operation-index)

### Orders

#### placeOrder

**Place Order** · **Partial** via Command LIMIT IOC, M4 place_market_order and place_stop_order · Sandbox listed

`POST https://api.dhan.co/v2/orders`

- **Headers** `access-token`
- **Required JSON on page** `transactionType`, `exchangeSegment`, `productType`, `orderType`, `validity`, `securityId`, `quantity`
- **Schema requires** `dhanClientId`
- Supply both account and security ID. Verify fills separately.

```python
call(
    "placeOrder",
    body={'dhanClientId': '<your-client-id>',
     'correlationId': 'dhan-docs-test',
     'transactionType': 'BUY',
     'exchangeSegment': 'NSE_EQ',
     'productType': 'CNC',
     'orderType': 'MARKET',
     'validity': 'DAY',
     'securityId': '14366',
     'quantity': 1,
     'disclosedQuantity': 0,
     'price': 0,
     'triggerPrice': 0,
     'afterMarketOrder': False},
)
```

**HTTP 200** `{orderId: string, orderStatus: string}`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Body | `dhanClientId` | string |
| Body | `correlationId` | string |
| Body | `transactionType` | enum / `BUY`, `SELL` |
| Body | `exchangeSegment` | enum / `NSE_EQ`, `NSE_FNO`, `NSE_COMM`, `BSE_EQ`, `BSE_FNO`, `MCX_COMM` |
| Body | `productType` | enum / `CNC`, `INTRADAY`, `MARGIN`, `MTF` |
| Body | `orderType` | enum / `LIMIT`, `MARKET`, `STOP_LOSS`, `STOP_LOSS_MARKET` |
| Body | `validity` | enum / `DAY`, `IOC` |
| Body | `securityId` | string |
| Body | `quantity` | int |
| Body | `disclosedQuantity` | int |
| Body | `price` | float |
| Body | `triggerPrice` | float |
| Body | `afterMarketOrder` | boolean |
| Body | `amoTime` | enum / `PRE_OPEN`, `OPEN`, `OPEN_30`, `OPEN_60` |
| Body | `algoId` | string |
| Response | `orderId` | string |
| Response | `orderStatus` | enum string |

</details>

#### getOrders

**Get Order Book** · **Implemented** via DhanBroker.account and M4 get_orders · Sandbox listed

`GET https://api.dhan.co/v2/orders`

- **Headers** `access-token`
- **Body** None

```python
call("getOrders")
```

**HTTP 200** `[{dhanClientId: string, orderId: string, exchangeOrderId: string, correlationId: string, orderStatus: string, transactionType: string, exchangeSegment: string, productType: string, orderType: string, validity: string, tradingSymbol: string, securityId: string, quantity: integer, disclosedQuantity: integer, price: number, triggerPrice: number, afterMarketOrder: boolean, boProfitValue: number, boStopLossValue: number, legName: string, createTime: string, updateTime: string, exchangeTime: string, drvExpiryDate: string, drvOptionType: string, drvStrikePrice: number, omsErrorCode: string, omsErrorDescription: string, algoId: string, remainingQuantity: integer, averageTradedPrice: number, filledQty: integer}]`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Response | `dhanClientId` | string |
| Response | `orderId` | string |
| Response | `exchangeOrderId` | string |
| Response | `correlationId` | string |
| Response | `orderStatus` | enum string |
| Response | `transactionType` | enum string |
| Response | `exchangeSegment` | enum string |
| Response | `productType` | enum string |
| Response | `orderType` | enum string |
| Response | `validity` | enum string |
| Response | `tradingSymbol` | string |
| Response | `securityId` | string |
| Response | `quantity` | int |
| Response | `disclosedQuantity` | int |
| Response | `price` | float |
| Response | `triggerPrice` | float |
| Response | `afterMarketOrder` | boolean |
| Response | `boProfitValue` | float |
| Response | `boStopLossValue` | float |
| Response | `legName` | enum string |
| Response | `createTime` | string |
| Response | `updateTime` | string |
| Response | `exchangeTime` | string |
| Response | `drvExpiryDate` | string |
| Response | `drvOptionType` | enum string |
| Response | `drvStrikePrice` | float |
| Response | `omsErrorCode` | string |
| Response | `omsErrorDescription` | string |
| Response | `algoId` | string |
| Response | `remainingQuantity` | integer |
| Response | `averageTradedPrice` | integer |
| Response | `filledQty` | integer |

</details>

#### getOrderById

**Get Order by ID** · **Implemented** via M4 poll_order via get_order_by_id · Sandbox listed

`GET https://api.dhan.co/v2/orders/{orderId}`

- **Headers** `access-token`
- **Required path** `orderId`
- **Body** None

```python
call("getOrderById", path={'orderId': '112111182198'})
```

**HTTP 200** `{dhanClientId: string, orderId: string, exchangeOrderId: string, correlationId: string, orderStatus: string, transactionType: string, exchangeSegment: string, productType: string, orderType: string, validity: string, tradingSymbol: string, securityId: string, quantity: integer, disclosedQuantity: integer, price: number, triggerPrice: number, afterMarketOrder: boolean, boProfitValue: number, boStopLossValue: number, legName: string, createTime: string, updateTime: string, exchangeTime: string, drvExpiryDate: string, drvOptionType: string, drvStrikePrice: number, omsErrorCode: string, omsErrorDescription: string, algoId: string, remainingQuantity: integer, averageTradedPrice: number, filledQty: integer}`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Path | `order-id` | string |
| Response | `dhanClientId` | string |
| Response | `order-id` | string |
| Response | `exchangeOrderId` | string |
| Response | `correlationId` | string |
| Response | `orderStatus` | enum string |
| Response | `transactionType` | enum string |
| Response | `exchangeSegment` | enum string |
| Response | `productType` | enum string |
| Response | `orderType` | enum string |
| Response | `validity` | enum string |
| Response | `tradingSymbol` | string |
| Response | `securityId` | string |
| Response | `quantity` | int |
| Response | `disclosedQuantity` | int |
| Response | `price` | float |
| Response | `triggerPrice` | float |
| Response | `afterMarketOrder` | boolean |
| Response | `boProfitValue` | float |
| Response | `boStopLossValue` | float |
| Response | `legName` | enum string |
| Response | `createTime` | string |
| Response | `updateTime` | string |
| Response | `exchangeTime` | string |
| Response | `drvExpiryDate` | string |
| Response | `drvOptionType` | enum string |
| Response | `drvStrikePrice` | float |
| Response | `omsErrorCode` | string |
| Response | `omsErrorDescription` | string |
| Response | `algoId` | string |
| Response | `remainingQuantity` | integer |
| Response | `averageTradedPrice` | integer |
| Response | `filledQty` | integer |

</details>

#### modifyOrder

**Modify Order** · **Future** · Sandbox listed

`PUT https://api.dhan.co/v2/orders/{orderId}`

- **Headers** `access-token`
- **Required path** `orderId`
- **Required JSON on page** `dhanClientId`, `orderId`, `orderType`, `validity`
- Match the path ID to the body and verify open quantity.

```python
call(
    "modifyOrder",
    path={'orderId': '112111182198'},
    body={'dhanClientId': '<your-client-id>',
     'orderId': '112111182198',
     'orderType': 'LIMIT',
     'quantity': 1,
     'price': 12.9,
     'disclosedQuantity': 0,
     'triggerPrice': 0,
     'validity': 'DAY',
     'legName': 'NA'},
)
```

**HTTP 200** `{orderId: string, orderStatus: string}`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Path | `order-id` | string |
| Body | `dhanClientId` | string |
| Body | `orderId` | string |
| Body | `orderType` | enum / `LIMIT`, `MARKET`, `STOP_LOSS`, `STOP_LOSS_MARKET` |
| Body | `quantity` | int |
| Body | `price` | float |
| Body | `disclosedQuantity` | int |
| Body | `triggerPrice` | float |
| Body | `validity` | enum / `DAY`, `IOC` |
| Body | `legName` | enum / `ENTRY_LEG`, `STOP_LOSS_LEG`, `TARGET_LEG`, `NA` |
| Response | `orderId` | string |
| Response | `orderStatus` | enum string |

</details>

#### cancelOrder

**Cancel Order** · **Partial** via M4 cancel_order with live gate · Sandbox listed

`DELETE https://api.dhan.co/v2/orders/{orderId}`

- **Headers** `access-token`
- **Required path** `orderId`
- **Body** None
- OpenAPI also describes 200. Check for fills after cancellation.

```python
call("cancelOrder", path={'orderId': '112111182198'})
```

**HTTP 202** `{orderId: string, orderStatus: string}`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Path | `order-id` | string |
| Response | `orderId` | string |
| Response | `orderStatus` | enum string |

</details>

#### sliceOrder

**Slice Order** · **Future** · Sandbox listed

`POST https://api.dhan.co/v2/orders/slicing`

- **Headers** `access-token`
- **Required JSON on page** `dhanClientId`, `transactionType`, `exchangeSegment`, `productType`, `orderType`, `validity`, `quantity`, `price`
- Supply securityId as well. Track each returned child separately.

```python
call(
    "sliceOrder",
    body={'dhanClientId': '<your-client-id>',
     'correlationId': 'dhan-docs-test',
     'transactionType': 'BUY',
     'exchangeSegment': 'NSE_EQ',
     'productType': 'CNC',
     'orderType': 'MARKET',
     'validity': 'DAY',
     'securityId': '14366',
     'quantity': 1,
     'disclosedQuantity': 0,
     'price': 0,
     'triggerPrice': 0,
     'afterMarketOrder': False},
)
```

**HTTP 200** `[{orderId: string, orderStatus: string}]`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Body | `dhanClientId` | string |
| Body | `correlationId` | string |
| Body | `transactionType` | enum / `BUY`, `SELL` |
| Body | `exchangeSegment` | enum / `NSE_EQ`, `NSE_FNO`, `NSE_COMM`, `BSE_EQ`, `BSE_FNO`, `MCX_COMM` |
| Body | `productType` | enum / `CNC`, `INTRADAY`, `MARGIN`, `MTF` |
| Body | `orderType` | enum / `LIMIT`, `MARKET`, `STOP_LOSS`, `STOP_LOSS_MARKET` |
| Body | `validity` | enum / `DAY`, `IOC` |
| Body | `securityId` | string |
| Body | `quantity` | int |
| Body | `disclosedQuantity` | int |
| Body | `price` | float |
| Body | `triggerPrice` | float |
| Body | `afterMarketOrder` | boolean |
| Body | `amoTime` | enum / `PRE_OPEN`, `OPEN`, `OPEN_30`, `OPEN_60` |
| Body | `algoId` | string |
| Response | `orderId` | string |
| Response | `orderStatus` | enum string |

</details>

#### getOrderByCorrelationId

**Get Order by Correlation ID** · **Implemented** via Command reconcile and M4 find_order_by_tag · Sandbox listed

`GET https://api.dhan.co/v2/orders/external/{correlationId}`

- **Headers** `access-token`
- **Required path** `correlationId`
- **Body** None

```python
call("getOrderByCorrelationId", path={'correlationId': 'dhan-docs-test'})
```

**HTTP 200** `{dhanClientId: string, orderId: string, correlationId: string, orderStatus: string, transactionType: string, exchangeSegment: string, productType: string, orderType: string, validity: string, tradingSymbol: string, securityId: string, quantity: integer, disclosedQuantity: integer, price: number, triggerPrice: number, afterMarketOrder: boolean, boProfitValue: number, boStopLossValue: number, legName: string, createTime: string, updateTime: string, exchangeTime: string, drvExpiryDate: string, drvOptionType: string, drvStrikePrice: number, omsErrorCode: string, omsErrorDescription: string, algoId: string, remainingQuantity: integer, averageTradedPrice: number, filledQty: integer}`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Path | `correlation-id` | string |
| Response | `dhanClientId` | string |
| Response | `orderId` | string |
| Response | `correlation-id` | string |
| Response | `orderStatus` | enum string |
| Response | `transactionType` | enum string |
| Response | `exchangeSegment` | enum string |
| Response | `productType` | enum string |
| Response | `orderType` | enum string |
| Response | `validity` | enum string |
| Response | `tradingSymbol` | string |
| Response | `securityId` | string |
| Response | `quantity` | int |
| Response | `disclosedQuantity` | int |
| Response | `price` | float |
| Response | `triggerPrice` | float |
| Response | `afterMarketOrder` | boolean |
| Response | `boProfitValue` | float |
| Response | `boStopLossValue` | float |
| Response | `legName` | enum string |
| Response | `createTime` | string |
| Response | `updateTime` | string |
| Response | `exchangeTime` | string |
| Response | `drvExpiryDate` | string |
| Response | `drvOptionType` | enum string |
| Response | `drvStrikePrice` | float |
| Response | `omsErrorCode` | string |
| Response | `omsErrorDescription` | string |
| Response | `algoId` | string |
| Response | `remainingQuantity` | integer |
| Response | `averageTradedPrice` | integer |
| Response | `filledQty` | integer |

</details>

#### getTrades

**Get Trade Book** · **Implemented** via DhanBroker.account via get_trade_book · Sandbox listed

`GET https://api.dhan.co/v2/trades`

- **Headers** `access-token`
- **Body** None

```python
call("getTrades")
```

**HTTP 200** `[{dhanClientId: string, orderId: string, exchangeOrderId: string, exchangeTradeId: string, transactionType: string, exchangeSegment: string, productType: string, orderType: string, tradingSymbol: string, customSymbol: string, securityId: string, tradedQuantity: integer, tradedPrice: number, createTime: string, updateTime: string, exchangeTime: string, drvExpiryDate: string, drvOptionType: string, drvStrikePrice: number}]`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Response | `dhanClientId` | string |
| Response | `orderId` | string |
| Response | `exchangeOrderId` | string |
| Response | `exchangeTradeId` | string |
| Response | `transactionType` | enum string |
| Response | `exchangeSegment` | enum string |
| Response | `productType` | enum string |
| Response | `orderType` | enum string |
| Response | `tradingSymbol` | string |
| Response | `customSymbol` | string |
| Response | `securityId` | string |
| Response | `tradedQuantity` | int |
| Response | `tradedPrice` | float |
| Response | `createTime` | string |
| Response | `updateTime` | string |
| Response | `exchangeTime` | string |
| Response | `drvExpiryDate` | string |
| Response | `drvOptionType` | enum string |
| Response | `drvStrikePrice` | float |

</details>

#### getTradesByOrderId

**Get Trades for Order** · **Read adapter** · Sandbox listed

`GET https://api.dhan.co/v2/trades/{orderId}`

- **Headers** `access-token`
- **Required path** `orderId`
- **Body** None

```python
call("getTradesByOrderId", path={'orderId': '112111182198'})
```

**HTTP 200** `[{dhanClientId: string, orderId: string, exchangeOrderId: string, exchangeTradeId: string, transactionType: string, exchangeSegment: string, productType: string, orderType: string, tradingSymbol: string, securityId: string, tradedQuantity: integer, tradedPrice: number, createTime: string, updateTime: string, exchangeTime: string, drvExpiryDate: string, drvOptionType: string, drvStrikePrice: number}]`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Path | `order-id` | string |
| Response | `dhanClientId` | string |
| Response | `order-id` | string |
| Response | `exchangeOrderId` | string |
| Response | `exchangeTradeId` | string |
| Response | `transactionType` | enum string |
| Response | `exchangeSegment` | enum string |
| Response | `productType` | enum string |
| Response | `orderType` | enum string |
| Response | `tradingSymbol` | string |
| Response | `securityId` | string |
| Response | `tradedQuantity` | int |
| Response | `tradedPrice` | float |
| Response | `createTime` | string |
| Response | `updateTime` | string |
| Response | `exchangeTime` | string |
| Response | `drvExpiryDate` | string |
| Response | `drvOptionType` | enum string |
| Response | `drvStrikePrice` | float |

</details>

[Back to operation index](#operation-index)

### Super Order

#### placeSuperOrder

**Place Super Order** · **Future** · Outside sandbox list

`POST https://api.dhan.co/v2/super/orders`

- **Headers** `access-token`
- **Required JSON on page** `dhanClientId`, `transactionType`, `exchangeSegment`, `productType`, `orderType`, `securityId`, `quantity`, `price`, `targetPrice`, `stopLossPrice`, `trailingJump`

```python
call(
    "placeSuperOrder",
    body={'dhanClientId': '<your-client-id>',
     'correlationId': 'dhan-docs-test',
     'transactionType': 'BUY',
     'exchangeSegment': 'NSE_EQ',
     'productType': 'CNC',
     'orderType': 'LIMIT',
     'securityId': '14366',
     'quantity': 1,
     'price': 13,
     'targetPrice': 14,
     'stopLossPrice': 12.5,
     'trailingJump': 0.1},
)
```

**HTTP 200** `{orderId: string, orderStatus: string}`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Body | `dhanClientId` | string |
| Body | `correlationId` | string |
| Body | `transactionType` | enum / `BUY`, `SELL` |
| Body | `exchangeSegment` | enum / `NSE_EQ`, `NSE_FNO`, `NSE_COMM`, `BSE_EQ`, `BSE_FNO`, `MCX_COMM` |
| Body | `productType` | enum / `CNC`, `INTRADAY`, `MARGIN`, `MTF` |
| Body | `orderType` | enum / `LIMIT`, `MARKET` |
| Body | `securityId` | string |
| Body | `quantity` | int |
| Body | `price` | float |
| Body | `targetPrice` | float |
| Body | `stopLossPrice` | float |
| Body | `trailingJump` | float |
| Response | `orderId` | string |
| Response | `orderStatus` | enum string |

</details>

#### getSuperOrders

**Get Super Orders** · **Read adapter** · Outside sandbox list

`GET https://api.dhan.co/v2/super/orders`

- **Headers** `access-token`
- **Body** None

```python
call("getSuperOrders")
```

**HTTP 200** `[{dhanClientId: string, algoId: string, orderId: string, correlationId: string, orderStatus: string, transactionType: string, exchangeSegment: string, productType: string, orderType: string, validity: string, tradingSymbol: string, securityId: string, quantity: integer, remainingQuantity: integer, ltp: number, price: number, afterMarketOrder: boolean, legName: string, trailingJump: number, exchangeOrderId: string, createTime: string, updateTime: string, exchangeTime: string, omsErrorDescription: string, averageTradedPrice: integer, filledQty: integer, legDetails: [{legName: string, orderStatus: string, orderType: string, quantity: integer, remainingQuantity: integer, price: number, triggerPrice: number, exchangeOrderId: string}]}]`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Response | `dhanClientId` | string |
| Response | `algoId` | string |
| Response | `orderId` | string |
| Response | `correlationId` | string |
| Response | `orderStatus` | enum string |
| Response | `transactionType` | enum string |
| Response | `exchangeSegment` | enum string |
| Response | `productType` | enum string |
| Response | `orderType` | enum string |
| Response | `validity` | enum string |
| Response | `tradingSymbol` | string |
| Response | `securityId` | string |
| Response | `quantity` | int |
| Response | `remainingQuantity` | int |
| Response | `ltp` | float |
| Response | `price` | float |
| Response | `afterMarketOrder` | boolean |
| Response | `legName` | enum string |
| Response | `trailingJump` | float |
| Response | `exchangeOrderId` | string |
| Response | `createTime` | string |
| Response | `updateTime` | string |
| Response | `exchangeTime` | string |
| Response | `omsErrorDescription` | string |
| Response | `averageTradedPrice` | integer |
| Response | `filledQty` | integer |
| Response | `legDetails` | []array |

</details>

#### modifySuperOrder

**Modify Super Order** · **Future** · Outside sandbox list

`PUT https://api.dhan.co/v2/super/orders/{orderId}`

- **Headers** `access-token`
- **Required path** `orderId`
- **Required JSON on page** `dhanClientId`, `orderId`, `orderType`, `legName`, `quantity`, `price`, `targetPrice`, `stopLossPrice`, `trailingJump`

```python
call(
    "modifySuperOrder",
    path={'orderId': '112111182198'},
    body={'dhanClientId': '<your-client-id>',
     'orderId': '112111182198',
     'orderType': 'LIMIT',
     'legName': 'ENTRY_LEG',
     'quantity': 1,
     'price': 13,
     'targetPrice': 14,
     'stopLossPrice': 12.5,
     'trailingJump': 0.1},
)
```

**HTTP 200** `{orderId: string, orderStatus: string}`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Path | `order-id` | string |
| Body | `dhanClientId` | string |
| Body | `orderId` | string |
| Body | `orderType` | enum / `LIMIT`, `MARKET` |
| Body | `legName` | enum / `ENTRY_LEG`, `TARGET_LEG`, `STOP_LOSS_LEG` |
| Body | `quantity` | int |
| Body | `price` | float |
| Body | `targetPrice` | float |
| Body | `stopLossPrice` | float |
| Body | `trailingJump` | float |
| Response | `order-id` | string |
| Response | `orderStatus` | enum string |

</details>

#### cancelSuperOrderLeg

**Cancel Super Order Leg** · **Future** · Outside sandbox list

`DELETE https://api.dhan.co/v2/super/orders/{orderId}/{legName}`

- **Headers** `access-token`
- **Required path** `orderId`, `legName`
- **Body** None
- The prose also describes an empty 202. Verify each affected leg.

```python
call("cancelSuperOrderLeg", path={'orderId': '112111182198', 'legName': 'TARGET_LEG'})
```

**HTTP 200** `{orderId: string, orderStatus: string}`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Path | `order-id` | string |
| Path | `order-leg` | string / `ENTRY_LEG`, `TARGET_LEG`, `STOP_LOSS_LEG` |
| Response | `order-id` | string |
| Response | `orderStatus` | enum string |

</details>

[Back to operation index](#operation-index)

### Portfolio

#### getHoldings

**Get Holdings** · **Implemented** via DhanBroker.account and M4 get_account_book · Sandbox listed

`GET https://api.dhan.co/v2/holdings`

- **Headers** `access-token`
- **Body** None

```python
call("getHoldings")
```

**HTTP 200** `[{exchange: string, tradingSymbol: string, securityId: string, isin: string, totalQty: integer, dpQty: integer, t1Qty: integer, mtf_t1_qty: integer, mtf_qty: integer, availableQty: integer, collateralQty: integer, avgCostPrice: number, lastTradedPrice: number}]`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Response | `exchange` | enum string |
| Response | `tradingSymbol` | string |
| Response | `securityId` | string |
| Response | `isin` | string |
| Response | `totalQty` | int |
| Response | `dpQty` | int |
| Response | `t1Qty` | int |
| Response | `mtf_t1_qty` | int |
| Response | `mtf_qty` | int |
| Response | `availableQty` | int |
| Response | `collateralQty` | int |
| Response | `avgCostPrice` | float |
| Response | `lastTradedPrice` | float |

</details>

#### getPositions

**Get Positions** · **Implemented** via DhanBroker.account and M4 get_account_book · Sandbox listed

`GET https://api.dhan.co/v2/positions`

- **Headers** `access-token`
- **Body** None

```python
call("getPositions")
```

**HTTP 200** `[{dhanClientId: string, tradingSymbol: string, securityId: string, positionType: string, exchangeSegment: string, productType: string, buyAvg: number, buyQty: integer, costPrice: number, sellAvg: number, sellQty: integer, netQty: integer, realizedProfit: number, unrealizedProfit: number, rbiReferenceRate: number, multiplier: integer, carryForwardBuyQty: integer, carryForwardSellQty: integer, carryForwardBuyValue: number, carryForwardSellValue: number, dayBuyQty: integer, daySellQty: integer, dayBuyValue: number, daySellValue: number, drvExpiryDate: string, drvOptionType: string, drvStrikePrice: number, crossCurrency: boolean}]`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Response | `dhanClientId` | string |
| Response | `tradingSymbol` | string |
| Response | `securityId` | string |
| Response | `positionType` | enum string |
| Response | `exchangeSegment` | enum string |
| Response | `productType` | enum string |
| Response | `buyAvg` | float |
| Response | `buyQty` | int |
| Response | `costPrice` | float |
| Response | `sellAvg` | float |
| Response | `sellQty` | int |
| Response | `netQty` | int |
| Response | `realizedProfit` | float |
| Response | `unrealizedProfit` | float |
| Response | `rbiReferenceRate` | float |
| Response | `multiplier` | int |
| Response | `carryForwardBuyQty` | int |
| Response | `carryForwardSellQty` | int |
| Response | `carryForwardBuyValue` | float |
| Response | `carryForwardSellValue` | float |
| Response | `dayBuyQty` | int |
| Response | `daySellQty` | int |
| Response | `dayBuyValue` | float |
| Response | `daySellValue` | float |
| Response | `drvExpiryDate` | string |
| Response | `drvOptionType` | enum string |
| Response | `drvStrikePrice` | float |
| Response | `crossCurrency` | boolean |

</details>

#### exitAllPositions

**Exit All Positions** · **Future** · Outside sandbox list

`DELETE https://api.dhan.co/v2/positions`

- **Headers** `access-token`
- **Body** None
- Account-wide. OpenAPI also describes 200. Verify orders and exposure.

```python
call("exitAllPositions")
```

**HTTP 202** Empty body

#### convertPosition

**Convert Position** · **Future** · Sandbox listed

`POST https://api.dhan.co/v2/positions/convert`

- **Headers** `access-token`
- **Schema requires** `dhanClientId`, `fromProductType`, `exchangeSegment`, `positionType`, `securityId`, `tradingSymbol`, `convertQty`, `toProductType`

```python
call(
    "convertPosition",
    body={'dhanClientId': '<your-client-id>',
     'fromProductType': 'INTRADAY',
     'exchangeSegment': 'NSE_EQ',
     'positionType': 'LONG',
     'securityId': '14366',
     'convertQty': 1,
     'toProductType': 'CNC',
     'tradingSymbol': 'IDEA'},
)
```

**HTTP 202** Empty body

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Body | `dhanClientId` | string |
| Body | `fromProductType` | enum / `CNC`, `INTRADAY`, `MARGIN` |
| Body | `exchangeSegment` | enum / `NSE_EQ`, `NSE_FNO`, `BSE_EQ`, `BSE_FNO`, `MCX_COMM` |
| Body | `positionType` | enum / `LONG`, `SHORT`, `CLOSED` |
| Body | `securityId` | string |
| Body | `convertQty` | int |
| Body | `toProductType` | enum / `CNC`, `INTRADAY`, `MARGIN` |

</details>

[Back to operation index](#operation-index)

### Funds

#### getFundLimits

**Get Fund Limits** · **Implemented** via connection.connect, DhanBroker.account and M4 get_available_balance_inr · Sandbox listed

`GET https://api.dhan.co/v2/fundlimit`

- **Headers** `access-token`
- **Body** None

```python
call("getFundLimits")
```

**HTTP 200** `{dhanClientId: string, availabelBalance: number, sodLimit: number, collateralAmount: number, receiveableAmount: number, utilizedAmount: number, blockedPayoutAmount: number, withdrawableBalance: number}`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Response | `dhanClientId` | string |
| Response | `availabelBalance` | float |
| Response | `sodLimit` | float |
| Response | `collateralAmount` | float |
| Response | `receiveableAmount` | float |
| Response | `utilizedAmount` | float |
| Response | `blockedPayoutAmount` | float |
| Response | `withdrawableBalance` | float |

</details>

#### calculateMargin

**Calculate Margin** · **Read adapter** · Sandbox listed

`POST https://api.dhan.co/v2/margincalculator`

- **Headers** `access-token`
- **Required JSON on page** `dhanClientId`, `exchangeSegment`, `transactionType`, `quantity`, `productType`, `securityId`
- **Schema requires** `price`

```python
call(
    "calculateMargin",
    body={'dhanClientId': '<your-client-id>',
     'exchangeSegment': 'NSE_EQ',
     'transactionType': 'BUY',
     'quantity': 1,
     'productType': 'CNC',
     'securityId': '14366',
     'price': 12.97,
     'triggerPrice': 0},
)
```

**HTTP 200** `{totalMargin: number, spanMargin: number, exposureMargin: number, availableBalance: number, variableMargin: number, insufficientBalance: number, brokerage: number, leverage: string}`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Body | `dhanClientId` | string |
| Body | `exchangeSegment` | enum / `NSE_EQ`, `NSE_FNO`, `NSE_COMM`, `BSE_EQ`, `BSE_FNO`, `MCX_COMM` |
| Body | `transactionType` | enum / `BUY`, `SELL` |
| Body | `quantity` | int |
| Body | `productType` | enum / `CNC`, `INTRADAY`, `MARGIN`, `MTF` |
| Body | `securityId` | string |
| Body | `price` | float |
| Body | `triggerPrice` | float |
| Response | `totalMargin` | float |
| Response | `spanMargin` | float |
| Response | `exposureMargin` | float |
| Response | `availableBalance` | float |
| Response | `variableMargin` | float |
| Response | `insufficientBalance` | float |
| Response | `brokerage` | float |
| Response | `leverage` | string |

</details>

#### calculateMultiMargin

**Calculate Multi-Order Margin** · **Future** · Outside sandbox list

`POST https://api.dhan.co/v2/margincalculator/multi`

- **Headers** `access-token`
- **Required JSON on page** `dhanClientId`, `scripList[0].exchangeSegment`, `scripList[0].transactionType`, `scripList[0].quantity`, `scripList[0].productType`, `scripList[0].securityId`
- See the schema conflict above before serializing flags or the instrument list.

```python
call(
    "calculateMultiMargin",
    body={'dhanClientId': '<your-client-id>',
     'includePosition': 'false',
     'includeOrder': 'false',
     'scripList': [{'exchangeSegment': 'NSE_EQ',
                    'transactionType': 'BUY',
                    'quantity': 1,
                    'productType': 'CNC',
                    'securityId': '14366',
                    'price': 12.97,
                    'triggerPrice': 0}]},
)
```

**HTTP 200** `{clientId: string, totalMargin: number, spanMargin: number, exposure: number, equityMargin: number, foMargin: number, commodity: number, currency: number}`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Body | `dhanClientId` | string |
| Body | `includePosition` | enum / `true`, `false` |
| Body | `includeOrder` | enum / `true`, `false` |
| Body | `scripList[0].exchangeSegment` | enum / `NSE_EQ`, `NSE_FNO`, `NSE_COMM`, `BSE_EQ`, `BSE_FNO`, `MCX_COMM` |
| Body | `scripList[0].transactionType` | enum / `BUY`, `SELL` |
| Body | `scripList[0].quantity` | int |
| Body | `scripList[0].productType` | enum / `CNC`, `INTRADAY`, `MARGIN`, `MTF` |
| Body | `scripList[0].securityId` | string |
| Body | `scripList[0].price` | float |
| Body | `scripList[0].triggerPrice` | float |
| Response | `clientId` | string |
| Response | `totalMargin` | float |
| Response | `spanMargin` | float |
| Response | `exposure` | float |
| Response | `equityMargin` | float |
| Response | `foMargin` | float |
| Response | `commodity` | float |
| Response | `currency` | float |

</details>

[Back to operation index](#operation-index)

### Market Quote

#### getLTP

**Get LTP** · **Read adapter** · Outside sandbox list

`POST https://api.dhan.co/v2/marketfeed/ltp`

- **Headers** `access-token`, `client-id`
- **JSON body** One or more segment keys with arrays of integer security IDs

```python
call("getLTP", body={'NSE_EQ': [14366], 'NSE_FNO': [58992], 'BSE_EQ': [532822]})
```

**HTTP 200** `{data: {<segment>: {<securityId>: {last_price: number}}}, status: string}`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Body | `NSE_EQ` | int-array |
| Body | `NSE_FNO` | int-array |
| Body | `BSE_EQ` | int-array |

</details>

#### getOHLC

**Get OHLC** · **Read adapter** · Outside sandbox list

`POST https://api.dhan.co/v2/marketfeed/ohlc`

- **Headers** `access-token`, `client-id`
- **JSON body** One or more segment keys with arrays of integer security IDs

```python
call("getOHLC", body={'NSE_EQ': [14366], 'NSE_FNO': [58992], 'BSE_EQ': [532822]})
```

**HTTP 200** `{data: {<segment>: {<securityId>: {last_price: number, ohlc: {open: number, high: number, low: number, close: number}}}}, status: string}`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Body | `NSE_EQ` | int-array |
| Body | `NSE_FNO` | int-array |
| Body | `BSE_EQ` | int-array |

</details>

#### getQuote

**Get Full Quote** · **Implemented** via DhanBroker.quotes, portfolio_quotes and M4 quote_prices · Outside sandbox list

`POST https://api.dhan.co/v2/marketfeed/quote`

- **Headers** `access-token`, `client-id`
- **JSON body** One or more segment keys with arrays of integer security IDs

```python
call("getQuote", body={'NSE_EQ': [14366], 'NSE_FNO': [58992], 'BSE_EQ': [532822]})
```

**HTTP 200** `{data: {<segment>: {<securityId>: {average_price: number, buy_quantity: integer, sell_quantity: integer, last_price: number, last_quantity: integer, last_trade_time: string, lower_circuit_limit: number, upper_circuit_limit: number, net_change: number, volume: integer, oi: integer, ohlc: {open: number, high: number, low: number, close: number}, depth: {buy: [{quantity: integer, price: number, orders: integer}], sell: [{quantity: integer, price: number, orders: integer}]}}}}, status: string}`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Body | `NSE_EQ` | int-array |
| Body | `NSE_FNO` | int-array |
| Body | `BSE_EQ` | int-array |

</details>

[Back to operation index](#operation-index)

### Historical Data

#### getDailyHistorical

**Get Daily Historical Data** · **Partial** via M2 DhanHistoricalClient.daily for analysis · Sandbox listed

`POST https://api.dhan.co/v2/charts/historical`

- **Headers** `access-token`
- **Schema requires** `securityId`, `exchangeSegment`, `instrument`, `fromDate`, `toDate`
- The end date is exclusive. The fixture uses expiryCode 0 for cash equity.

```python
call(
    "getDailyHistorical",
    body={'securityId': '14366',
     'exchangeSegment': 'NSE_EQ',
     'instrument': 'EQUITY',
     'expiryCode': 0,
     'oi': 'false',
     'fromDate': '2026-11-10',
     'toDate': '2026-11-13'},
)
```

**HTTP 200** `{open: [number], high: [number], low: [number], close: [number], volume: [integer], timestamp: [integer], open_interest: [integer]}`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Body | `securityId` | string |
| Body | `exchangeSegment` | enum / `NSE_EQ`, `NSE_FNO`, `BSE_EQ`, `BSE_FNO`, `MCX_COMM`, `IDX_I` |
| Body | `instrument` | string |
| Body | `expiryCode` | int |
| Body | `oi` | string |
| Body | `fromDate` | string |
| Body | `toDate` | string |
| Response | `open` | float |
| Response | `high` | float |
| Response | `low` | float |
| Response | `close` | float |
| Response | `volume` | int |
| Response | `open_interest` | int |
| Response | `timestamp` | int |

</details>

#### getIntradayHistorical

**Get Intraday Historical Data** · **Partial** via Desk history at 1m and M4 fetch_intraday_candles at 15m · Sandbox listed

`POST https://api.dhan.co/v2/charts/intraday`

- **Headers** `access-token`
- **Schema requires** `securityId`, `exchangeSegment`, `instrument`, `interval`, `fromDate`, `toDate`
- The broker supports 1, 5, 15, 25 and 60 minutes.

```python
call(
    "getIntradayHistorical",
    body={'securityId': '14366',
     'exchangeSegment': 'NSE_EQ',
     'instrument': 'EQUITY',
     'interval': '5',
     'oi': 'false',
     'fromDate': '2026-11-13',
     'toDate': '2026-11-14'},
)
```

**HTTP 200** `{open: [number], high: [number], low: [number], close: [number], volume: [integer], timestamp: [integer], open_interest: [integer]}`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Body | `securityId` | string |
| Body | `exchangeSegment` | enum / `NSE_EQ`, `NSE_FNO`, `BSE_EQ`, `BSE_FNO`, `MCX_COMM`, `IDX_I` |
| Body | `instrument` | string |
| Body | `interval` | enum / `1`, `5`, `15`, `25`, `60` |
| Body | `oi` | string |
| Body | `fromDate` | string |
| Body | `toDate` | string |
| Response | `open` | float |
| Response | `high` | float |
| Response | `low` | float |
| Response | `close` | float |
| Response | `volume` | int |
| Response | `open_interest` | int |
| Response | `timestamp` | int |

</details>

[Back to operation index](#operation-index)

### Option Chain

#### getOptionChain

**Get Option Chain** · **Read adapter** · Outside sandbox list

`POST https://api.dhan.co/v2/optionchain`

- **Headers** `access-token`, `client-id`
- **Required JSON on page** `UnderlyingScrip`
- Provide segment and expiry to select a specific contract.

```python
call("getOptionChain", body={'UnderlyingScrip': 13, 'UnderlyingSeg': 'IDX_I', 'Expiry': '2026-11-17'})
```

**HTTP 200** `{data: {last_price: number, oc: {25800.000000: {ce: {average_price: number, greeks: {delta: number, theta: number, gamma: number, vega: number}, implied_volatility: number, last_price: number, oi: integer, previous_close_price: number, previous_oi: integer, previous_volume: integer, security_id: integer, top_ask_price: number, top_ask_quantity: integer, top_bid_price: number, top_bid_quantity: integer, volume: integer}, pe: {average_price: number, greeks: {delta: number, theta: number, gamma: number, vega: number}, implied_volatility: number, last_price: number, oi: integer, previous_close_price: number, previous_oi: integer, previous_volume: integer, security_id: integer, top_ask_price: number, top_ask_quantity: integer, top_bid_price: number, top_bid_quantity: integer, volume: integer}}}}, status: string}`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Body | `UnderlyingScrip` | int |
| Body | `UnderlyingSeg` | string |
| Body | `Expiry` | string |

</details>

#### getExpiryList

**Get Expiry List** · **Read adapter** · Outside sandbox list

`POST https://api.dhan.co/v2/optionchain/expirylist`

- **Headers** `access-token`, `client-id`
- **Required JSON on page** `UnderlyingScrip`
- Supply the segment to disambiguate the underlying.

```python
call("getExpiryList", body={'UnderlyingScrip': 13, 'UnderlyingSeg': 'IDX_I'})
```

**HTTP 200** `{data: [string], status: string}`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Body | `UnderlyingScrip` | int |
| Body | `UnderlyingSeg` | string |
| Response | `data[]` | array |

</details>

[Back to operation index](#operation-index)

### Market Analytics

#### fetchTechnicalData

**Technical Data** · **Read adapter** · Outside sandbox list

`POST https://api.dhan.co/v2/data/technical`

- **Headers** `access-token`
- **Required JSON on page** `securityId`, `exchangeSegment`, `instrument`, `timeframe`, `indicators`

```python
call(
    "fetchTechnicalData",
    body={'securityId': '14366',
     'exchangeSegment': 'NSE_EQ',
     'instrument': 'EQUITY',
     'timeframe': 'D',
     'indicators': ['SMA_20', 'RSI_14']},
)
```

**HTTP 200** `{securityId: string, timeframe: string, data: {SMA_20: {value: number}, RSI_14: {value: number}}}`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Body | `securityId` | string |
| Body | `exchangeSegment` | enum / `NSE_EQ`, `IDX_I` |
| Body | `instrument` | enum / `INDEX`, `EQUITY` |
| Body | `timeframe` | enum / `1`, `5`, `15`, `D` |
| Body | `indicators` | array / `SMA_5`, `SMA_10`, `SMA_20`, `SMA_50`, `SMA_100`, `SMA_200`, `EMA_5`, `EMA_10`, `EMA_20`, `EMA_50`, `EMA_100`, `EMA_200`, `RSI_14`, `MACD_HIST`, `STOCH`, `STOCHRSI_14`, `ATR_14`, `ADX_14`, `UO`, `ROC`, `WILLR`, `PIVOT_CLASSIC`, `PIVOT_FIBONACCI`, `PIVOT_CAMARILLA` |

</details>

#### fetchFundamentalData

**Company Info** · **Read adapter** · Outside sandbox list

`POST https://api.dhan.co/v2/data/companyinfo`

- **Headers** `access-token`
- **Required JSON on page** `securityId`, `exchangeSegment`, `instrument`, `metrics`

```python
call(
    "fetchFundamentalData",
    body={'securityId': '14366',
     'exchangeSegment': 'NSE_EQ',
     'instrument': 'EQUITY',
     'metrics': ['CO']},
)
```

**HTTP 200** `{securityId: string, data: {CO: {MARKET_CAP: string, INDUSTRY: string, SECTOR: string, DIVIDEND_YIELD: string, EPS: string, EBITDA: string, BOOK_VALUE: string, FIFTY_TWO_WEEK_HIGH: string, FIFTY_TWO_WEEK_LOW: string}}}`

The annexure lists the following string fields by metric group.

- **CO** `MARKET_CAP`, `INDUSTRY`, `SECTOR`, `DIVIDEND_YIELD`, `EPS`, `EBITDA`, `BOOK_VALUE`, `FIFTY_TWO_WEEK_HIGH`, `FIFTY_TWO_WEEK_LOW`
- **RATIOS** `PE_RATIO`, `PB_RATIO`, `DEBT_TO_EQUITY`, `PE_TO_SECTOR_PE`, `ROE`, `ROCE`, `INDUSTRY_EPS`, `INDUSTRY_DEBT_TO_EQUITY`, `INDUSTRY_PB_RATIO`, `INDUSTRY_CURRENT_RATIO`, `INDUSTRY_DIVIDEND_YIELD`, `INDUSTRY_OPERATING_MARGIN`
- **SHP** `REPORTING_PERIOD`, `PROMOTER_HOLDING`, `DII_HOLDING`, `CHANGE_IN_DII_HOLDING`, `FII_HOLDING`, `CHANGE_IN_FII_HOLDING`, `PUBLIC_HOLDING`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Body | `securityId` | string |
| Body | `exchangeSegment` | enum / `NSE_EQ`, `BSE_EQ` |
| Body | `instrument` | enum / `EQUITY` |
| Body | `metrics` | array / `CO`, `RATIOS`, `SHP` |

</details>

#### fetchMarketMovers

**Market Movers** · **Read adapter** · Outside sandbox list

`POST https://api.dhan.co/v2/data/marketmovers`

- **Headers** `access-token`
- **Required JSON on page** `exchangeSegment`, `instrument`, `category`
- Use limit 1 to 100. The universe filter applies to equities only.

```python
call(
    "fetchMarketMovers",
    body={'exchangeSegment': 'NSE_EQ',
     'instrument': ['EQUITY'],
     'category': 'PRICE_GAINERS',
     'universe': 'NIFTY_50',
     'limit': 5},
)
```

**HTTP 200** `{exchangeSegment: string, category: string, data: [{securityId: string, exchangeSegment: string, tradingSymbol: string, displayName: string, instrument: string, expiry: null, strikePrice: number, tickSize: number, lotSize: integer, ltp: number, change: number, changePercent: number, volume: integer, tradedValue: number, underlyingSecurityId: string, underlyingLtp: number, premiumDiscount: number, premiumDiscountPercent: number, openInterest: integer, openInterestChange: integer, openInterestChangePercent: number, putCallRatio: number}]}`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Body | `exchangeSegment` | enum / `NSE_FNO`, `BSE_FNO`, `NSE_COMM`, `MCX_COMM`, `NSE_EQ`, `BSE_EQ` |
| Body | `instrument` | array / `OPTIDX`, `OPTSTK`, `OPTFUT`, `FUTIDX`, `FUTSTK`, `FUTCOM`, `EQUITY` |
| Body | `category` | enum / `HIGHEST_OI`, `OI_GAINERS`, `OI_LOSERS`, `TOP_VOLUME`, `PRICE_GAINERS`, `PRICE_LOSERS` |
| Body | `expiry` | string |
| Body | `universe` | enum / `ALL`, `FNO_STOCKS`, `NIFTY_50`, `NIFTY_BANK`, `FINNIFTY`, `INDIA_VIX`, `NIFTY_MIDCAP`, `NIFTY_NEXT_50`, `NIFTY_SMALLCAP_50`, `NIFTY_MIDCAP_50`, `NIFTY_100`, `NIFTY_200`, `NIFTY_500`, `NIFTY_MIDCAP_100`, `NIFTY_MIDCAP_150`, `NIFTY_SMALLCAP_100`, `NIFTY_SMALLCAP_250`, `NIFTY_MICROCAP_250`, `NIFTY_AUTO`, `NIFTY_PRIVATE_BANK`, `NIFTY_FMCG`, `NIFTY_ENERGY`, `NIFTY_INFRA`, `NIFTY_IT`, `NIFTY_MEDIA`, `NIFTY_METAL`, `NIFTY_MNC`, `NIFTY_PHARMA`, `NIFTY_PSU_BANK`, `NIFTY_REALTY`, `NIFTY_SERVICES_SECTOR`, `NIFTY_CONSUMPTION`, `GIFT_NIFTY` |
| Body | `limit` | int |

</details>

#### fetchNewsHeadline

**Live News Headline** · **Read adapter** · Outside sandbox list

`POST https://api.dhan.co/v2/data/newsheadline`

- **Headers** `access-token`
- **Required JSON on page** `dhanClientId`, `categories`, `limit`
- Use limit 1 to 50. Omit universe for unscoped news.

```python
call("fetchNewsHeadline", body={'dhanClientId': '<your-client-id>', 'categories': ['ALL'], 'limit': 10})
```

**HTTP 200** `{data: {latestNews: [{newsObject: {overallSentiment: string, title: string, text: string}, category: string, subCategory: string, publishDate: string, stockName: string, isinCode: string, smSymbol: string, nseScripCode: integer, bseScripCode: integer, displaySymbol: string, tickSize: number, lotSize: integer}]}}`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Body | `dhanClientId` | string |
| Body | `categories` | array / `ALL`, `COMPANIES`, `EQUITY_MARKETS`, `DEBT_MARKETS`, `IPO`, `GLOBAL`, `INDIAN_ECONOMY`, `GLOBAL_ECONOMY`, `CURRENCY`, `COMMODITIES`, `CRYPTOCURRENCIES`, `GOVERNMENT_POLICY_AND_REGULATION`, `INFRASTRUCTURE`, `INTERNATIONAL_TRADE`, `INVESTMENT_IDEAS`, `REAL_ESTATE`, `STARTUPS`, `TECHNOLOGY`, `MUTUAL_FUNDS` |
| Body | `limit` | int |
| Body | `universe` | enum / `PORTFOLIO`, `WATCHLIST` |
| Body | `stockList` | array |

</details>

[Back to operation index](#operation-index)

### Conditional and Multi Order

#### placeConditionalTrigger

**Place Conditional Order** · **Future** · Outside sandbox list

`POST https://api.dhan.co/v2/alerts/orders`

- **Headers** `access-token`
- **Required JSON on page** `dhanClientId`, `condition.comparisonType`, `condition.exchangeSegment`, `condition.securityId`, `condition.timeFrame`, `condition.operator`, `condition.expDate`, `condition.frequency`, `orders[0].transactionType`, `orders[0].exchangeSegment`, `orders[0].productType`, `orders[0].orderType`, `orders[0].securityId`, `orders[0].quantity`, `orders[0].validity`, `orders[0].price`
- **Schema requires** `condition`, `orders`

```python
call(
    "placeConditionalTrigger",
    body={'dhanClientId': '<your-client-id>',
     'condition': {'comparisonType': 'PRICE_WITH_VALUE',
                   'exchangeSegment': 'NSE_EQ',
                   'securityId': '14366',
                   'timeFrame': 'DAY',
                   'operator': 'CROSSING_UP',
                   'comparingValue': 14,
                   'expDate': '2026-12-31',
                   'frequency': 'ONCE',
                   'userNote': 'dhan-docs-test'},
     'orders': [{'transactionType': 'BUY',
                 'exchangeSegment': 'NSE_EQ',
                 'productType': 'CNC',
                 'orderType': 'LIMIT',
                 'securityId': '14366',
                 'quantity': 1,
                 'validity': 'DAY',
                 'price': '14.05',
                 'discQuantity': '0',
                 'triggerPrice': '0'}]},
)
```

**HTTP 200** `{alertId: string, alertStatus: string}`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Body | `dhanClientId` | string |
| Body | `condition.comparisonType` | enum / `TECHNICAL_WITH_VALUE`, `TECHNICAL_WITH_INDICATOR`, `TECHNICAL_WITH_CLOSE`, `PRICE_WITH_VALUE` |
| Body | `condition.exchangeSegment` | enum / `NSE_EQ`, `BSE_EQ`, `IDX_I` |
| Body | `condition.securityId` | string |
| Body | `condition.indicatorName` | string |
| Body | `condition.timeFrame` | enum / `DAY`, `ONE_MIN`, `FIVE_MIN`, `FIFTEEN_MIN` |
| Body | `condition.operator` | enum / `CROSSING_UP`, `CROSSING_DOWN`, `CROSSING_ANY_SIDE`, `GREATER_THAN`, `LESS_THAN`, `GREATER_THAN_EQUAL`, `LESS_THAN_EQUAL`, `EQUAL`, `NOT_EQUAL` |
| Body | `condition.comparingValue` | float |
| Body | `condition.comparingIndicatorName` | string |
| Body | `condition.expDate` | string |
| Body | `condition.frequency` | enum / `ONCE` |
| Body | `condition.userNote` | string |
| Body | `orders[0].transactionType` | enum / `BUY`, `SELL` |
| Body | `orders[0].exchangeSegment` | enum / `NSE_EQ`, `NSE_FNO`, `NSE_COMM`, `BSE_EQ`, `BSE_FNO`, `MCX_COMM` |
| Body | `orders[0].productType` | enum / `CNC`, `INTRADAY`, `MARGIN`, `MTF` |
| Body | `orders[0].orderType` | enum / `LIMIT`, `MARKET`, `STOP_LOSS`, `STOP_LOSS_MARKET` |
| Body | `orders[0].securityId` | string |
| Body | `orders[0].quantity` | int |
| Body | `orders[0].validity` | enum / `DAY`, `IOC` |
| Body | `orders[0].price` | string |
| Body | `orders[0].discQuantity` | string |
| Body | `orders[0].triggerPrice` | string |

</details>

#### getAllConditionalTriggers

**Get All Conditional Orders** · **Read adapter** · Outside sandbox list

`GET https://api.dhan.co/v2/alerts/orders`

- **Headers** `access-token`
- **Body** None

```python
call("getAllConditionalTriggers")
```

**HTTP 200** `[{alertId: string, alertStatus: string, createdTime: string, triggeredTime: string, lastPrice: number, condition: {comparisonType: string, exchangeSegment: string, securityId: string, indicatorName: string, timeFrame: string, operator: string, comparingValue: integer, comparingIndicatorName: string, expDate: string, frequency: string, userNote: string}, orders: [{transactionType: string, exchangeSegment: string, productType: string, orderType: string, securityId: string, quantity: integer, validity: string, price: string, discQuantity: string, triggerPrice: string}]}]`

#### placeMultiOrder

**Place Multi Order** · **Future** · Outside sandbox list

`POST https://api.dhan.co/v2/alerts/multi/orders`

- **Headers** `access-token`
- **Required JSON on page** `dhanClientId`, `orders[0].sequence`, `orders[0].transactionType`, `orders[0].exchangeSegment`
- **Schema requires** `orders`

```python
call(
    "placeMultiOrder",
    body={'dhanClientId': '<your-client-id>',
     'orders': [{'sequence': '1',
                 'correlationId': 'dhan-docs-test',
                 'transactionType': 'BUY',
                 'exchangeSegment': 'NSE_EQ',
                 'productType': 'CNC',
                 'orderType': 'MARKET',
                 'validity': 'DAY',
                 'securityId': '14366',
                 'quantity': 1,
                 'afterMarketOrder': False,
                 'price': 0,
                 'triggerPrice': 0,
                 'disclosedQuantity': 0}]},
)
```

**HTTP 200** `{orders: [{orderId: string, sequence: string, orderStatus: string}]}`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Body | `dhanClientId` | string |
| Body | `orders[0].sequence` | string |
| Body | `orders[0].correlationId` | string |
| Body | `orders[0].transactionType` | enum / `BUY`, `SELL` |
| Body | `orders[0].exchangeSegment` | enum / `NSE_EQ`, `NSE_FNO`, `NSE_COMM`, `BSE_EQ`, `BSE_FNO`, `MCX_COMM` |
| Body | `orders[0].productType` | enum / `CNC`, `INTRADAY`, `MARGIN`, `MTF` |
| Body | `orders[0].orderType` | enum / `LIMIT`, `MARKET`, `STOP_LOSS`, `STOP_LOSS_MARKET` |
| Body | `orders[0].validity` | enum / `DAY`, `IOC` |
| Body | `orders[0].securityId` | string |
| Body | `orders[0].quantity` | int |
| Body | `orders[0].afterMarketOrder` | boolean |
| Body | `orders[0].amoTime` | enum / `PRE_OPEN`, `OPEN`, `OPEN_30`, `OPEN_60` |
| Body | `orders[0].price` | float |
| Body | `orders[0].triggerPrice` | float |
| Body | `orders[0].disclosedQuantity` | int |

</details>

#### getConditionalTriggerById

**Get Conditional Order by ID** · **Read adapter** · Outside sandbox list

`GET https://api.dhan.co/v2/alerts/orders/{alertId}`

- **Headers** `access-token`
- **Required path** `alertId`
- **Body** None

```python
call("getConditionalTriggerById", path={'alertId': '1100000123'})
```

**HTTP 200** `{alertId: string, alertStatus: string, createdTime: string, triggeredTime: string, lastPrice: number, condition: {comparisonType: string, exchangeSegment: string, securityId: string, indicatorName: string, timeFrame: string, operator: string, comparingValue: integer, comparingIndicatorName: string, expDate: string, frequency: string, userNote: string}, orders: [{transactionType: string, exchangeSegment: string, productType: string, orderType: string, securityId: string, quantity: integer, validity: string, price: string, discQuantity: string, triggerPrice: string}]}`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Path | `alertId` | string |

</details>

#### modifyConditionalTrigger

**Modify Conditional Order** · **Future** · Outside sandbox list

`PUT https://api.dhan.co/v2/alerts/orders/{alertId}`

- **Headers** `access-token`
- **Required path** `alertId`
- **Required JSON on page** `dhanClientId`, `condition.comparisonType`, `condition.exchangeSegment`, `condition.securityId`, `condition.timeFrame`, `condition.operator`, `condition.expDate`, `condition.frequency`, `orders[0].transactionType`, `orders[0].exchangeSegment`, `orders[0].productType`, `orders[0].orderType`, `orders[0].securityId`, `orders[0].quantity`, `orders[0].validity`, `orders[0].price`
- **Schema requires** `condition`, `orders`

```python
call(
    "modifyConditionalTrigger",
    path={'alertId': '1100000123'},
    body={'dhanClientId': '<your-client-id>',
     'alertId': '1100000123',
     'condition': {'comparisonType': 'PRICE_WITH_VALUE',
                   'exchangeSegment': 'NSE_EQ',
                   'securityId': '14366',
                   'timeFrame': 'DAY',
                   'operator': 'CROSSING_UP',
                   'comparingValue': 14.5,
                   'expDate': '2026-12-31',
                   'frequency': 'ONCE',
                   'userNote': 'dhan-docs-test'},
     'orders': [{'transactionType': 'BUY',
                 'exchangeSegment': 'NSE_EQ',
                 'productType': 'CNC',
                 'orderType': 'LIMIT',
                 'securityId': '14366',
                 'quantity': 1,
                 'validity': 'DAY',
                 'price': '14.55',
                 'discQuantity': '0',
                 'triggerPrice': '0'}]},
)
```

**HTTP 200** `{alertId: string, alertStatus: string}`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Path | `alertId` | string |
| Body | `dhanClientId` | string |
| Body | `alertId` | string |
| Body | `condition.comparisonType` | enum / `TECHNICAL_WITH_VALUE`, `TECHNICAL_WITH_INDICATOR`, `TECHNICAL_WITH_CLOSE`, `PRICE_WITH_VALUE` |
| Body | `condition.exchangeSegment` | enum / `NSE_EQ`, `BSE_EQ`, `IDX_I` |
| Body | `condition.securityId` | string |
| Body | `condition.indicatorName` | string |
| Body | `condition.timeFrame` | enum / `DAY`, `ONE_MIN`, `FIVE_MIN`, `FIFTEEN_MIN` |
| Body | `condition.operator` | enum / `CROSSING_UP`, `CROSSING_DOWN`, `CROSSING_ANY_SIDE`, `GREATER_THAN`, `LESS_THAN`, `GREATER_THAN_EQUAL`, `LESS_THAN_EQUAL`, `EQUAL`, `NOT_EQUAL` |
| Body | `condition.comparingValue` | float |
| Body | `condition.comparingIndicatorName` | string |
| Body | `condition.expDate` | string |
| Body | `condition.frequency` | enum / `ONCE` |
| Body | `condition.userNote` | string |
| Body | `orders[0].transactionType` | enum / `BUY`, `SELL` |
| Body | `orders[0].exchangeSegment` | enum / `NSE_EQ`, `NSE_FNO`, `NSE_COMM`, `BSE_EQ`, `BSE_FNO`, `MCX_COMM` |
| Body | `orders[0].productType` | enum / `CNC`, `INTRADAY`, `MARGIN`, `MTF` |
| Body | `orders[0].orderType` | enum / `LIMIT`, `MARKET`, `STOP_LOSS`, `STOP_LOSS_MARKET` |
| Body | `orders[0].securityId` | string |
| Body | `orders[0].quantity` | int |
| Body | `orders[0].validity` | enum / `DAY`, `IOC` |
| Body | `orders[0].price` | string |
| Body | `orders[0].discQuantity` | string |
| Body | `orders[0].triggerPrice` | string |
| Response | `alertId` | string |
| Response | `alertStatus` | enum string |

</details>

#### deleteConditionalTrigger

**Delete Conditional Order** · **Future** · Outside sandbox list

`DELETE https://api.dhan.co/v2/alerts/orders/{alertId}`

- **Headers** `access-token`
- **Required path** `alertId`
- **Body** None

```python
call("deleteConditionalTrigger", path={'alertId': '1100000123'})
```

**HTTP 200** `{alertId: string, alertStatus: string}`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Path | `alertId` | string |
| Response | `alertId` | string |
| Response | `alertStatus` | enum string |

</details>

[Back to operation index](#operation-index)

### EDIS

#### generateTpin

**Generate T-PIN** · **Future** · Sandbox listed

`GET https://api.dhan.co/v2/edis/tpin`

- **Headers** `access-token`
- **Body** None
- Side-effecting GET. Do not prefetch or retry.

```python
call("generateTpin")
```

**HTTP 202** Empty body

#### generateEdisForm

**Generate eDIS Form** · **Future** · Sandbox listed

`POST https://api.dhan.co/v2/edis/bulkform`

- **Headers** `access-token`
- **Required JSON on page** `isin`, `exchange`, `segment`

```python
call("generateEdisForm", body={'isin': ['INE669E01016'], 'exchange': 'NSE', 'segment': 'EQ', 'bulk': False})
```

**HTTP 200** `{dhanClientId: string, edisFormHtml: string}`

**OpenAPI variant only** `POST https://api.dhan.co/v2/edis/form` with `access-token`. The schema has no individual required flags. The ZIP illustrates a scalar ISIN and quantity. Same response keys as above.

```python
call("singleEdisSpec", body={'isin': 'INE733E01010', 'qty': 1, 'exchange': 'NSE', 'segment': 'EQ', 'bulk': False})
```

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Body | `isin` | array |
| Body | `exchange` | enum / `NSE`, `BSE`, `MCX`, `ALL` |
| Body | `segment` | enum / `EQ`, `COMM`, `FNO` |
| Body | `bulk` | boolean |
| Response | `dhanClientId` | string |
| Response | `edisFormHtml` | string |

</details>

#### edisInquiry

**EDIS Status Inquiry** · **Read adapter** · Sandbox listed

`GET https://api.dhan.co/v2/edis/inquire/{isin}`

- **Headers** `access-token`
- **Required path** `isin`
- **Body** None

```python
call("edisInquiry", path={'isin': 'INE669E01016'})
```

**HTTP 200** `{clientId: string, isin: string, totalQty: string, aprvdQty: string, status: string, remark: string}`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Path | `isin` | string |
| Response | `clientId` | string |
| Response | `isin` | string |
| Response | `totalQty` | string |
| Response | `aprvdQty` | string |
| Response | `status` | enum string |
| Response | `remark` | string |

</details>

[Back to operation index](#operation-index)

### Trader's Control

#### manageKillSwitch

**Manage Kill Switch** · **Future** · Sandbox listed

`POST https://api.dhan.co/v2/killswitch`

- **Headers** `access-token`
- **Required query** `killSwitchStatus`
- **Body** None
- Use the query parameter shown in the sample and schema.

```python
call("manageKillSwitch", query={'killSwitchStatus': 'ACTIVATE'})
```

**HTTP 200** `{killSwitchStatus: string}`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Query | `killSwitchStatus` | string / `ACTIVATE`, `DEACTIVATE` |
| Response | `killSwitchStatus` | string |

</details>

#### getKillSwitchStatus

**Kill Switch Status** · **Read adapter** · Outside sandbox list

`GET https://api.dhan.co/v2/killswitch`

- **Headers** `access-token`
- **Body** None

```python
call("getKillSwitchStatus")
```

**HTTP 200** `{dhanClientId: string, killSwitchStatus: string}`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Response | `dhanClientId` | string |
| Response | `killSwitchStatus` | string |

</details>

#### configurePnlExit

**Configure P&L Based Exit** · **Future** · Outside sandbox list

`POST https://api.dhan.co/v2/pnlExit`

- **Headers** `access-token`
- **JSON body** No individual field marked required
- Include thresholds, scope and kill-switch choice even though the page marks no required fields.

```python
call(
    "configurePnlExit",
    body={'dhanClientId': '<your-client-id>',
     'profitValue': 1500,
     'lossValue': 500,
     'productType': ['INTRADAY'],
     'enableKillSwitch': False},
)
```

**HTTP 200** `{pnlExitStatus: string, message: string}`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Body | `dhanClientId` | string |
| Body | `profitValue` | float |
| Body | `lossValue` | float |
| Body | `productType[0]` | enum / `INTRADAY`, `DELIVERY` |
| Body | `enableKillSwitch` | boolean |

</details>

#### stopPnlExit

**Stop P&L Based Exit** · **Future** · Outside sandbox list

`DELETE https://api.dhan.co/v2/pnlExit`

- **Headers** `access-token`
- **Body** None

```python
call("stopPnlExit")
```

**HTTP 200** `{pnlExitStatus: string, message: string}`

#### getPnlExit

**Get P&L Based Exit** · **Read adapter** · Outside sandbox list

`GET https://api.dhan.co/v2/pnlExit`

- **Headers** `access-token`
- **Body** None

```python
call("getPnlExit")
```

**HTTP 200** `{pnlExitStatus: string, profit: number, loss: number, enableKillSwitch: boolean, productType: [string]}`

[Back to operation index](#operation-index)

### Statement

#### getLedgerReport

**Ledger Report** · **Read adapter** · Sandbox listed

`GET https://api.dhan.co/v2/ledger`

- **Headers** `access-token`
- **Required query** `from-date`, `to-date`
- **Body** None
- Supply both dates in YYYY-MM-DD format as required by OpenAPI.

```python
call("getLedgerReport", query={'from-date': '2026-11-01', 'to-date': '2026-11-13'})
```

**HTTP 200** `[{dhanClientId: string, narration: string, voucherdate: string, exchange: string, voucherdesc: string, vouchernumber: string, debit: string, credit: string, runbal: string}]`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Query | `from-date` | string (date) |
| Query | `to-date` | string (date) |
| Response | `dhanClientId` | string |
| Response | `narration` | string |
| Response | `voucherdate` | string |
| Response | `exchange` | string |
| Response | `voucherdesc` | string |
| Response | `vouchernumber` | string |
| Response | `debit` | string |
| Response | `credit` | string |
| Response | `runbal` | string |

</details>

#### getTradeHistory

**Trade History** · **Partial** via DhanBroker.purchase_history for recent holdings, first page only · Sandbox listed

`GET https://api.dhan.co/v2/trades/{fromDate}/{toDate}/{page}`

- **Headers** `access-token`
- **Required path** `fromDate`, `toDate`, `page`
- **Body** None
- Dates use YYYY-MM-DD. The first page is 0.

```python
call("getTradeHistory", path={'fromDate': '2026-11-01', 'toDate': '2026-11-13', 'page': 0})
```

**HTTP 200** `[{dhanClientId: string, orderId: string, exchangeOrderId: string, exchangeTradeId: string, transactionType: string, exchangeSegment: string, productType: string, orderType: string, customSymbol: string, securityId: string, tradedQuantity: integer, tradedPrice: number, isin: string, instrument: string, sebiTax: number, stt: number, brokerageCharges: number, serviceTax: number, exchangeTransactionCharges: number, stampDuty: number, createTime: string, updateTime: string, exchangeTime: string, drvExpiryDate: string, drvOptionType: string, drvStrikePrice: number}]`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Path | `from-date` | string |
| Path | `to-date` | string |
| Path | `page-number` | integer |
| Response | `dhanClientId` | string |
| Response | `orderId` | string |
| Response | `exchangeOrderId` | string |
| Response | `exchangeTradeId` | string |
| Response | `transactionType` | enum string |
| Response | `exchangeSegment` | enum string |
| Response | `productType` | enum string |
| Response | `orderType` | enum string |
| Response | `customSymbol` | string |
| Response | `securityId` | string |
| Response | `tradedQuantity` | int |
| Response | `tradedPrice` | float |
| Response | `isin` | string |
| Response | `instrument` | string |
| Response | `sebiTax` | float |
| Response | `stt` | float |
| Response | `brokerageCharges` | float |
| Response | `serviceTax` | float |
| Response | `exchangeTransactionCharges` | float |
| Response | `stampDuty` | float |
| Response | `createTime` | string |
| Response | `updateTime` | string |
| Response | `exchangeTime` | string |
| Response | `drvExpiryDate` | string |
| Response | `drvOptionType` | enum string |
| Response | `drvStrikePrice` | float |

</details>

[Back to operation index](#operation-index)

### Expired Options Data

#### getExpiredOptionsData

**Historical Rolling Options Data** · **Read adapter** · Outside sandbox list

`POST https://api.dhan.co/v2/charts/rollingoption`

- **Headers** `access-token`
- **Schema requires** `exchangeSegment`, `interval`, `securityId`, `instrument`, `expiryCode`, `expiryFlag`, `strike`, `drvOptionType`, `requiredData`, `fromDate`, `toDate`
- Confirm expiry coding. Use at most one day per call pending clarification.

```python
call(
    "getExpiredOptionsData",
    body={'exchangeSegment': 'NSE_FNO',
     'interval': '1',
     'securityId': '13',
     'instrument': 'OPTIDX',
     'expiryFlag': 'WEEK',
     'expiryCode': '1',
     'strike': 'ATM',
     'drvOptionType': 'CALL',
     'requiredData': ['open',
                      'high',
                      'low',
                      'close',
                      'iv',
                      'volume',
                      'oi',
                      'spot',
                      'strike'],
     'fromDate': '2026-10-27',
     'toDate': '2026-10-28'},
)
```

**HTTP 200** `{data: {ce: {open: [number], high: [number], low: [number], close: [number], volume: [integer], iv: [number], oi: [integer], spot: [number], strike: [number], timestamp: [integer]}, pe: null}}`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Body | `exchangeSegment` | enum / `NSE_FNO`, `BSE_FNO` |
| Body | `interval` | enum / `1`, `5`, `15`, `25`, `60` |
| Body | `securityId` | string |
| Body | `instrument` | enum / `OPTIDX`, `OPTSTK` |
| Body | `expiryFlag` | enum / `WEEK`, `MONTH` |
| Body | `expiryCode` | enum / `1`, `2`, `3` |
| Body | `strike` | string |
| Body | `drvOptionType` | enum / `CALL`, `PUT` |
| Body | `requiredData` | array / `open`, `high`, `low`, `close`, `iv`, `volume`, `strike`, `oi`, `spot` |
| Body | `fromDate` | string |
| Body | `toDate` | string |
| Response | `data.ce.open` | array |
| Response | `data.ce.high` | array |
| Response | `data.ce.low` | array |
| Response | `data.ce.close` | array |
| Response | `data.ce.volume` | array |
| Response | `data.ce.iv` | array |
| Response | `data.ce.oi` | array |
| Response | `data.ce.spot` | array |
| Response | `data.ce.strike` | array |
| Response | `data.ce.timestamp` | array |
| Response | `data.pe` | object |

</details>

[Back to operation index](#operation-index)

### Global Stocks

#### getGlobalStockOrders

**Get Order Book** · **Read adapter** · Outside sandbox list

`GET https://api.dhan.co/v2/globalstocks/orders`

- **Headers** `access-token`
- **Body** None

```python
call("getGlobalStockOrders")
```

**HTTP 200** `[{dhanClientId: string, orderId: string, exchangeOrderId: string, correlationId: string, transactionType: string, exchangeSegment: string, productType: string, orderType: string, validity: string, tradingSymbol: string, displayName: string, securityId: string, quantity: number, remainingQuantity: number, tradedQty: number, price: number, triggerPrice: number, avgTradedPrice: number, orderStatus: string, createTime: string, exchangeTime: string, updateTime: string, omsErrorCode: string, omsErrorDescription: string, afterMarketOrder: boolean, amount: number, lotSize: integer, fractionalFlag: boolean, legName: string, childOrders: []}]`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Response | `dhanClientId` | string |
| Response | `orderId` | string |
| Response | `exchangeOrderId` | string |
| Response | `correlationId` | string |
| Response | `transactionType` | string |
| Response | `exchangeSegment` | string |
| Response | `productType` | string |
| Response | `orderType` | enum string |
| Response | `validity` | string |
| Response | `tradingSymbol` | string |
| Response | `displayName` | string |
| Response | `securityId` | string |
| Response | `quantity` | float |
| Response | `remainingQuantity` | float |
| Response | `tradedQty` | float |
| Response | `price` | float |
| Response | `triggerPrice` | float |
| Response | `avgTradedPrice` | float |
| Response | `orderStatus` | enum string |
| Response | `createTime` | string |
| Response | `exchangeTime` | string |
| Response | `updateTime` | string |
| Response | `omsErrorCode` | string |
| Response | `omsErrorDescription` | string |
| Response | `afterMarketOrder` | boolean |
| Response | `amount` | float |
| Response | `lotSize` | integer |
| Response | `fractionalFlag` | boolean |
| Response | `legName` | string |
| Response | `childOrders` | array<object> |

</details>

#### placeGlobalStockOrder

**Place Order** · **Future** · Outside sandbox list

`POST https://api.dhan.co/v2/globalstocks/orders`

- **Headers** `access-token`
- **Required JSON on page** `transactionType`, `orderType`, `securityId`

```python
call(
    "placeGlobalStockOrder",
    body={'dhanClientId': '<your-client-id>',
     'correlationId': 'dhan-docs-test',
     'transactionType': 'BUY',
     'orderType': 'LIMIT',
     'securityId': '10003455',
     'quantity': 1,
     'price': 12.3,
     'triggerPrice': 0,
     'stopLossPrice': 0,
     'targetPrice': 0,
     'amount': 0,
     'afterMarketOrder': False},
)
```

**HTTP 200** `{orderId: string, orderStatus: string}`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Body | `dhanClientId` | string |
| Body | `correlationId` | string |
| Body | `transactionType` | enum / `BUY`, `SELL` |
| Body | `orderType` | enum / `MARKET`, `LIMIT`, `STOP_LOSS`, `STOP_LOSS_MARKET`, `AMOUNT` |
| Body | `securityId` | string |
| Body | `quantity` | float |
| Body | `price` | float |
| Body | `triggerPrice` | float |
| Body | `stopLossPrice` | float |
| Body | `targetPrice` | float |
| Body | `amount` | float |
| Body | `afterMarketOrder` | boolean |
| Response | `orderId` | string |
| Response | `orderStatus` | enum string |

</details>

#### getGlobalStockOrderById

**Get Order by Order ID** · **Read adapter** · Outside sandbox list

`GET https://api.dhan.co/v2/globalstocks/orders/{order-id}`

- **Headers** `access-token`
- **Required path** `order-id`
- **Body** None

```python
call("getGlobalStockOrderById", path={'order-id': '1226111300123'})
```

**HTTP 200** `[{dhanClientId: string, orderId: string, exchangeOrderId: string, correlationId: string, transactionType: string, exchangeSegment: string, productType: string, orderType: string, validity: string, tradingSymbol: string, displayName: string, securityId: string, quantity: number, remainingQuantity: number, tradedQty: number, price: number, triggerPrice: number, avgTradedPrice: number, orderStatus: string, createTime: string, exchangeTime: string, updateTime: string, omsErrorCode: string, omsErrorDescription: string, afterMarketOrder: boolean, amount: number, lotSize: integer, fractionalFlag: boolean, legName: string, childOrders: []}]`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Path | `order-id` | string |
| Response | `dhanClientId` | string |
| Response | `orderId` | string |
| Response | `exchangeOrderId` | string |
| Response | `correlationId` | string |
| Response | `transactionType` | string |
| Response | `exchangeSegment` | string |
| Response | `productType` | string |
| Response | `orderType` | enum string |
| Response | `validity` | string |
| Response | `tradingSymbol` | string |
| Response | `displayName` | string |
| Response | `securityId` | string |
| Response | `quantity` | float |
| Response | `remainingQuantity` | float |
| Response | `tradedQty` | float |
| Response | `price` | float |
| Response | `triggerPrice` | float |
| Response | `avgTradedPrice` | float |
| Response | `orderStatus` | enum string |
| Response | `createTime` | string |
| Response | `exchangeTime` | string |
| Response | `updateTime` | string |
| Response | `omsErrorCode` | string |
| Response | `omsErrorDescription` | string |
| Response | `afterMarketOrder` | boolean |
| Response | `amount` | float |
| Response | `lotSize` | integer |
| Response | `fractionalFlag` | boolean |
| Response | `legName` | string |
| Response | `childOrders` | array<object> |

</details>

#### modifyGlobalStockOrder

**Modify Order** · **Future** · Outside sandbox list

`PUT https://api.dhan.co/v2/globalstocks/orders/{order-id}`

- **Headers** `access-token`
- **Required path** `order-id`
- **Required JSON on page** `orderType`, `transactionType`, `securityId`
- Check legName versus legNo before use.

```python
call(
    "modifyGlobalStockOrder",
    path={'order-id': '1226111300123'},
    body={'dhanClientId': '<your-client-id>',
     'orderType': 'LIMIT',
     'transactionType': 'BUY',
     'securityId': '10003455',
     'quantity': 1,
     'price': 12.25,
     'legName': 'NA'},
)
```

**HTTP 200** `{orderId: string, orderStatus: string}`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Path | `order-id` | string |
| Body | `dhanClientId` | string |
| Body | `orderType` | enum / `MARKET`, `LIMIT`, `STOP_LOSS`, `STOP_LOSS_MARKET`, `AMOUNT` |
| Body | `transactionType` | enum / `BUY`, `SELL` |
| Body | `securityId` | string |
| Body | `quantity` | float |
| Body | `price` | float |
| Body | `legName` | enum / `ENTRY_LEG`, `STOP_LOSS_LEG`, `TARGET_LEG`, `NA` |
| Response | `orderId` | string |
| Response | `orderStatus` | enum string |

</details>

#### cancelGlobalStockOrder

**Cancel Order** · **Future** · Outside sandbox list

`DELETE https://api.dhan.co/v2/globalstocks/orders/{order-id}`

- **Headers** `access-token`
- **Required path** `order-id`
- **Body** None

```python
call("cancelGlobalStockOrder", path={'order-id': '1226111300123'})
```

**HTTP 200** `{orderId: string, orderStatus: string}`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Path | `order-id` | string |
| Response | `orderId` | string |
| Response | `orderStatus` | enum string |

</details>

#### globalStockTransEstimate

**Order Estimator** · **Read adapter** · Outside sandbox list

`POST https://api.dhan.co/v2/globalstocks/transEstimate`

- **Headers** `access-token`
- **Required JSON on page** `securityId`, `price`, `quantity`, `transactionType`

```python
call(
    "globalStockTransEstimate",
    body={'securityId': '10003455',
     'price': '12.30',
     'quantity': '1',
     'transactionType': 'BUY'},
)
```

**HTTP 200** `{brokerage: number, orderCharges: number, exchangeCharges: number, turnOverFee: number, gstCharges: number, otherCharges: number}`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Body | `securityId` | string |
| Body | `price` | string |
| Body | `quantity` | string |
| Body | `transactionType` | enum / `BUY`, `SELL` |
| Response | `brokerage` | number<float> |
| Response | `orderCharges` | number<float> |
| Response | `exchangeCharges` | number<float> |
| Response | `turnOverFee` | number<float> |
| Response | `gstCharges` | number<float> |
| Response | `otherCharges` | number<float> |

</details>

#### globalStockMarginCalculator

**Margin Calculator** · **Read adapter** · Outside sandbox list

`POST https://api.dhan.co/v2/globalstocks/margincalculator`

- **Headers** `access-token`
- **Required JSON on page** `securityId`, `price`, `quantity`, `transactionType`

```python
call(
    "globalStockMarginCalculator",
    body={'securityId': '10003455',
     'price': '12.30',
     'quantity': '1',
     'transactionType': 'BUY'},
)
```

**HTTP 200** `{brokerage: number, leverage: string, insufficientBal: number, totalMargin: number, availableBal: number}`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Body | `securityId` | string |
| Body | `price` | string |
| Body | `quantity` | string |
| Body | `transactionType` | enum / `BUY`, `SELL` |
| Response | `brokerage` | number<float> |
| Response | `leverage` | string |
| Response | `insufficientBal` | number<float> |
| Response | `totalMargin` | number<float> |
| Response | `availableBal` | number<float> |

</details>

#### getGlobalStockTrades

**Get Past Trades** · **Read adapter** · Outside sandbox list

`GET https://api.dhan.co/v2/globalstocks/trades`

- **Headers** `access-token`
- **Body** None

```python
call("getGlobalStockTrades")
```

**HTTP 200** `[{dhanClientId: string, orderId: string, exchangeOrderId: string, transactionType: string, exchangeSegment: string, productType: string, orderType: string, tradingSymbol: string, securityId: string, tradedQuantity: number, tradedPrice: number, tradeDate: string, createTime: string, exchangeTime: string, orderStatus: string, brokerage: number, otherCharges: number, tradeValue: number}]`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Response | `dhanClientId` | string |
| Response | `orderId` | string |
| Response | `exchangeOrderId` | string |
| Response | `transactionType` | string |
| Response | `exchangeSegment` | string |
| Response | `productType` | string |
| Response | `orderType` | string |
| Response | `tradingSymbol` | string |
| Response | `securityId` | string |
| Response | `tradedQuantity` | number<float> |
| Response | `tradedPrice` | number<float> |
| Response | `tradeDate` | string |
| Response | `createTime` | string |
| Response | `exchangeTime` | string |
| Response | `orderStatus` | string |
| Response | `brokerage` | number<float> |
| Response | `otherCharges` | number<float> |
| Response | `tradeValue` | number<float> |

</details>

#### getGlobalStockTradesByScrip

**Get Past Trades by Security Id** · **Read adapter** · Outside sandbox list

`GET https://api.dhan.co/v2/globalstocks/trades/{security-id}`

- **Headers** `access-token`
- **Required path** `security-id`
- **Body** None

```python
call("getGlobalStockTradesByScrip", path={'security-id': '10003455'})
```

**HTTP 200** `[{dhanClientId: string, orderId: string, exchangeOrderId: string, transactionType: string, exchangeSegment: string, productType: string, orderType: string, tradingSymbol: string, securityId: string, tradedQuantity: number, tradedPrice: number, tradeDate: string, createTime: string, exchangeTime: string, orderStatus: string, brokerage: number, otherCharges: number, tradeValue: number}]`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Path | `security-id` | string |
| Response | `dhanClientId` | string |
| Response | `orderId` | string |
| Response | `exchangeOrderId` | string |
| Response | `transactionType` | string |
| Response | `exchangeSegment` | string |
| Response | `productType` | string |
| Response | `orderType` | string |
| Response | `tradingSymbol` | string |
| Response | `securityId` | string |
| Response | `tradedQuantity` | number<float> |
| Response | `tradedPrice` | number<float> |
| Response | `tradeDate` | string |
| Response | `createTime` | string |
| Response | `exchangeTime` | string |
| Response | `orderStatus` | string |
| Response | `brokerage` | number<float> |
| Response | `otherCharges` | number<float> |
| Response | `tradeValue` | number<float> |

</details>

#### getGlobalStockMarketStatus

**Get Market Status** · **Read adapter** · Outside sandbox list

`GET https://api.dhan.co/v2/globalstocks/marketstatus`

- **Headers** `access-token`
- **Body** None
- Use the US session, independently of NSE market hours.

```python
call("getGlobalStockMarketStatus")
```

**HTTP 200** `{marketCloseTime: string, marketOpenTime: string, holidayFlag: boolean, status: string}`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Response | `marketCloseTime` | string |
| Response | `marketOpenTime` | string |
| Response | `holidayFlag` | boolean |
| Response | `status` | string |

</details>

#### getGlobalStockHoldings

**Get Holdings** · **Read adapter** · Outside sandbox list

`GET https://api.dhan.co/v2/globalstocks/holdings`

- **Headers** `access-token`
- **Body** None

```python
call("getGlobalStockHoldings")
```

**HTTP 200** `[{dhanClientId: string, tradingSymbol: string, displayName: string, securityId: string, exchange: string, quantity: number, avgCostPrice: number, costValue: number, currentValue: number, gainValue: number, ltp: number, prevClose: number, longTermFlag: string, lastUpdated: string}]`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Response | `dhanClientId` | string |
| Response | `tradingSymbol` | string |
| Response | `displayName` | string |
| Response | `securityId` | string |
| Response | `exchange` | string |
| Response | `quantity` | float |
| Response | `avgCostPrice` | float |
| Response | `costValue` | float |
| Response | `currentValue` | float |
| Response | `gainValue` | float |
| Response | `ltp` | float |
| Response | `prevClose` | float |
| Response | `longTermFlag` | string |
| Response | `lastUpdated` | string |

</details>

#### getGlobalStockFundLimit

**Get Fund Limit** · **Read adapter** · Outside sandbox list

`GET https://api.dhan.co/v2/globalstocks/fundlimit`

- **Headers** `access-token`
- **Body** None

```python
call("getGlobalStockFundLimit")
```

**HTTP 200** `{dhanClientId: string, availableCash: number, cashOnAccount: number, actualCash: number, settledCash: number, unsettledCash: number, marginUtilized: number}`

<details>
<summary>Page field types and values</summary>

| Location | Field | Page type and listed values |
|---|---|---|
| Response | `dhanClientId` | string |
| Response | `availableCash` | float |
| Response | `cashOnAccount` | float |
| Response | `actualCash` | float |
| Response | `settledCash` | float |
| Response | `unsettledCash` | float |
| Response | `marginUtilized` | float |

</details>

[Back to operation index](#operation-index)

## Maintenance

When updating this file, compare the current export and OpenAPI by method and normalized URL, then check required fields, types, success responses, the feature matrix and sandbox list. Reconcile differences explicitly. Recheck each implementation label against the active entry point, pinned dependencies and offline tests. Update this file in the same change. Keep one catalog.

OpenAPI SHA-256 for this review is `aa787c0a56d9f71a323dc9b2b3d5e235582ed2d4f105164754bd8107342e7970`.
## Desk M2 research
M2 reuses valid scanner evidence and owner-scoped charts. Missing or expired candle inputs use the existing History adapter and M4 broker for Dhan. DEEP_RESEARCH can resolve a Dhan instrument and read its company overview through DhanBroker.cash_company. The existing EPS helper shares this read. Industry or sector membership alone cannot verify event exposure. No order calls or credential changes.

## Deployment regression
The paper command desk passes confirmed simulated limits through M4 command_fill. Its worker guard uses PostgreSQL session locking. No live gateway or credential permissions changed. Nifty membership is validated before excluding non-EQ series. A real read-only funds request was denied, so no broker readiness is implied. See [deployment checks](../docs/deployment.md).

During Render deployments the standby process opens no desks and starts no Dhan renewal tasks. The replacement initializes linked accounts after acquiring the PostgreSQL worker lock.
