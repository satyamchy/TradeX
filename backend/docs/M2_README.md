# Module 2 - AI Analysis (TradingAgents)

Takes stock names (typed by hand, or Module 1's `candidates`), runs the TradingAgents
multi-agent research team on each, and returns **one JSON per stock** for Module 3.
It never places orders and never imports Modules 1, 3, 4 or 5.
A description of every file is in **`MODULE_FILES.md`**.

## How it is built (and why)

| Question | Answer |
|---|---|
| Replicate the GitHub repo? | **No - vendor it.** The upstream `tradingagents/` package (v0.7.1, ~10.7K lines, tested) is copied **unmodified** into `vendor/`. |
| What is our code? | A thin layer: settings, profiles, service (run + retry + save), extract (state -> JSON), schemas (contract), plus two optional extensions: Dhan prices and a knowledge file. |
| LangChain? | Yes. TradingAgents is LangGraph + LangChain chat models, so changing provider is **only env vars**. |
| Packages? | All in `backend/requirements.txt`. TradingAgents itself is **not** pip-installed. |

## Install and configure

```bash
cd backend
pip install -r requirements.txt
cp .env.example .env        # fill M2_LLM_PROVIDER, models and ONE provider API key
```
Switch provider = change 3 lines in `.env` (no code change):
```
M2_LLM_PROVIDER=google
M2_QUICK_MODEL=gemini-3.8-flash       # analysts, debaters, trader (many calls: cheap/fast)
M2_DEEP_MODEL=gemini-3.1-pro-preview  # research + portfolio manager (few calls: strong)
GOOGLE_API_KEY=...
```
The model must support **tool calling**. See `.env.example` for OpenAI, Claude, Groq, Ollama, mixed tiers.

## Use it

```python
from modules.M2_tradingagents import analyze_stock, analyze_stocks

one   = analyze_stock("RELIANCE", analysis_profile="INTRADAY", security_id="2885")
batch = analyze_stocks(module1_response["candidates"])      # straight from Module 1
payload_for_module_3 = one.model_dump(mode="json")
```
CLI (from `backend/`; real, paid LLM calls): `python -m modules.M2_tradingagents RELIANCE TCS --profile INTRADAY`
FastAPI: `app.include_router(create_router())` gives `POST /m2/analyze`, `POST /m2/analyze/batch`,
`GET /m2/results/{id}`, `GET /m2/profiles`. An analysis takes minutes: raise timeouts or use a background task.

## Optional: Dhan historical prices (off by default)

Yahoo Finance is the default price source. To read daily candles from Dhan instead:

1. Put `DHAN_ACCESS_TOKEN` (and `DHAN_CLIENT_ID`) in `.env`. You need a Dhan **Data API** subscription; tokens expire.
2. Allow it. Two independent levels:
   * `M2_DHAN_ENABLED=true` is the **master switch**. While false, Dhan is never called, whatever a request says.
   * `M2_DHAN_USE_BY_DEFAULT=true` makes every analysis use Dhan; otherwise a request opts in with `"use_dhan": true`.
3. **Role control:** `create_router(can_use_dhan=lambda request: ...)`. A caller your function rejects gets HTTP 403 if
   they ask for Dhan, and is forced onto Yahoo if they do not say.
4. The stock needs a numeric `security_id` (Module 1 provides it) and an NSE/BSE symbol; otherwise Yahoo is used
   and `warnings` says why.

What Dhan feeds: the stock-data tool, the indicators and the trader's price snapshot, for **that run's stock only**.
News, fundamentals and everything else stay on their normal sources.
If Dhan fails: `M2_DHAN_FALLBACK_TO_YAHOO=true` (default) lets Yahoo answer and the result says
`data_source: "DHAN_WITH_YAHOO_FALLBACK"` plus a `DHAN_FALLBACK` warning. With fallback off the analysis is
**fail-closed**: `data_source: "DHAN_FAILED"` and `rating: "REVIEW"`.
`data_source` is always one of `YAHOO | DHAN | DHAN_WITH_YAHOO_FALLBACK | DHAN_FAILED`.

Caveats: written from Dhan's public docs and tested with a fake HTTP layer, **not a live account**: run one stock and
check `data_source`. I could not confirm whether Dhan's daily candles are adjusted for splits/bonuses like Yahoo's:
check before trusting long moving averages across a corporate action. The token is read from the environment
per call and is never stored, logged or put in a result.

## Optional: knowledge file (extra context for the LLMs)

Put plain UTF-8 text in `backend/data/M2_tradingagents/knowledge/knowledge.txt` (see `knowledge.example.txt`).
Or point `M2_KNOWLEDGE_FILE` at another file (then a missing file produces a `KNOWLEDGE_UNAVAILABLE` warning).
* It is re-read on **every** analysis: edit the file and the next run uses it, no restart.
* It reaches **every agent** (analysts, debaters, managers, trader, risk team), framed as background that cannot
  override their role, tools or output format.
* It is sent with every agent call, so keep it short: `M2_KNOWLEDGE_MAX_CHARS` (default 6000) cuts it at a whole line
  and adds a `KNOWLEDGE_TRUNCATED` warning. Disable with `M2_KNOWLEDGE_ENABLED=false`.
* The result records `knowledge: {source, version, chars, truncated}`: `version` is a hash of the text, so you can
  always tell which version produced a rating. The text itself is not echoed into the JSON.
* **Later, from the database / a UI:** write a class with `get(agent_id) -> KnowledgeDoc | None` and pass
  `TradingAgentsService(knowledge_provider=YourDbProvider())`. Nothing else changes. Treat who may edit it as a
  security matter: the text steers every agent.

## Input

```json
{"symbol": "RELIANCE", "exchange": "NSE", "security_id": "2885",
 "analysis_profile": "INTRADAY", "analysis_date": "2026-11-05", "use_dhan": true}
```
Batch: `{"stocks": ["TCS", {"symbol": "RELIANCE", "security_id": "2885"}], "analysis_profile": "INTRADAY"}`
(plain names or Module 1 candidate objects). `analysis_date` defaults to today (IST). `analysts` can override the profile.
A bad symbol/profile/date is a validation error for one request; inside a batch it becomes a `FAILED` entry.

## Output (what Module 3 receives)

```json
{
  "analysis_id": "ANL_20261105103015_5e737a",
  "symbol": "RELIANCE.NS", "base_symbol": "RELIANCE", "exchange": "NSE", "security_id": "2885",
  "status": "COMPLETED",
  "rating": "BUY", "source_rating": "Overweight",
  "final_decision": "...portfolio manager write-up...",
  "research": {"technical_report": "...", "fundamental_report": null, "news_report": "...",
               "sentiment_report": "...", "bull_bear_analysis": "...", "trader_plan": "...", "risk_assessment": "..."},
  "analysis_profile": "INTRADAY", "analysis_date": "2026-11-05", "analysts": ["market","social","news"],
  "llm": {"provider": "openai", "quick_model": "gpt-6-luna", "deep_model": "gpt-6-sol"},
  "data_source": "YAHOO",
  "knowledge": {"source": "file", "version": "a1b2c3d4e5f6", "chars": 412, "truncated": false},
  "warnings": [], "error": null, "report_path": "reports/ANL_.../complete_report.html",
  "started_at": "...", "completed_at": "...", "duration_seconds": 214.7
}
```
**Rules for Module 3**
* `rating` is `BUY | HOLD | SELL | REVIEW`. **`REVIEW` = no readable or trustworthy decision -> REJECT, never HOLD.**
* `source_rating` keeps the 5 tiers (Buy, Overweight, Hold, Underweight, Sell): use it to size by conviction.
* `status: FAILED` has `rating: null` and `error {type, message, transient}`.
* Use `base_symbol` + `security_id` for Dhan. Module 3 must still read **live prices** itself.
* Check `completed_at` / `analysis_date` for freshness before acting; check `data_source` and `warnings`.
* A `null` research field means that analyst did not run in this profile.

Results are also saved to `backend/data/M2_tradingagents/results/<analysis_id>.json` (HTML report under `reports/`).

## Profiles (`profiles.py`)

| Profile | Analysts | Debate rounds | Use |
|---|---|---|---|
| INTRADAY | market, social, news | 1 | fastest/cheapest, skips slow fundamentals |
| SWING | all four | 1 | multi-day ideas |
| RESEARCH | all four | 2 | deepest, slowest, most expensive |

## Limits you should know

* **Daily data only** (Yahoo or Dhan daily candles). "INTRADAY" is the fast preset, not tick-level signals.
* Fundamentals for Indian stocks come from Yahoo and only for today's date.
* Social sources (StockTwits/Reddit) are US-centric; FRED macro data is US-only and optional.
* One stock = dozens of LLM calls = minutes and money. Keep `M2_MAX_PARALLEL=1` on free LLM tiers.
* LLM output is non-deterministic and not advice: it is ONE input to Module 3's own risk engine.
* TradingAgents keeps a memory log of its past calls (`data/.../memory/`); it learns from its own ratings, not from your executed trades.

## Tests

Follow [the regression setup](../../tests/README.md) and run the backend suite from the repository root.

```powershell
.\run-tests.cmd backend
```
No network, no cost. They include full runs of the **real** vendored LangGraph pipeline with a scripted fake LLM.
No live-LLM or live-Dhan test is included: do one stock yourself first.

## Upgrading TradingAgents
See `vendor/UPSTREAM.md`.
