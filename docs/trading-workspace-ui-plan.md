# TradeX workspace redesign

**Decision for review** — Make a selected stock the common starting point for research and paper trading. Keep the existing sidebar, top bar and scrolling content pane. Replace the repeated full process guide with one compact progress row and a help button for each step.

## Navigation and ownership

| Sidebar | Tabs or panels | Primary task |
| --- | --- | --- |
| Dashboard | Needs attention, running automations, paper balances, broker sync | Resolve a pending approval or resume work |
| Discover | Market Watch, Stock Scanner, saved scans | Find a symbol and open its workspace |
| Stock workspace | Overview, Analysis, Signals, Backtest, History | Understand one instrument and choose the next action |
| Paper trading | Manual, Automation, Risk limits | Review an entry or manage an automated run |
| Portfolio | Positions, Holdings, Exit approvals | Monitor exposure and manage an existing position |
| Orders & Funds | Orders, Trades, Funds | Reconcile orders and balances with a clearly labelled source |
| Activity | Decisions, Fills, Performance, API logs | Trace a run or investigate an error |
| Profile | Account, Controls, Broker settings, User management | Manage personal preferences and owner-only access |

The dashboard shows counts and a few urgent items. Each item links to its owning page with the relevant filter applied. Keep account balances, paper cash and simulated P&L separate. Viewer accounts retain their limited dashboard and profile.

## Desktop wireframe — illustrative state

```text
TradeX      PAPER · NSE wallet       Market open       Data as of 11:35 IST
──────────  ────────────────────────────────────────────────────────────────
Dashboard   NSE / RELIANCE                                 Change symbol
Discover    Overview   Analysis   Signals   Backtest   History
Stock       ────────────────────────────────────────────────────────────────
Trading     Price and volume · 5 min            │ Next action
Portfolio   [candlestick chart]                 │ Review manual entry
Orders      [volume]                            │ Configure automation
Activity                                        │ View existing position
Profile     Evidence                            │
            Technical report · source · age     │ Limits and availability
            Signal · reason · invalidation      │ Wallet · cash · restrictions
            [Expand report]                     │ Why is an action disabled?
```

On mobile, show the symbol and freshness first, then tabs, content and one sticky action menu. Open the order review as a full-screen step. Keep details and logs collapsed by default. Use text labels alongside status colours and make hints available on focus, click and tap.

## Three entry journeys

1. **Research a stock.** Search by company or symbol, or select a scanner result. Open the same workspace with exchange, symbol, timeframe and source intact. Show separate cards for technical evidence, AI research and strategy signals. Each report carries its provider, timestamp, input period, rationale, risks and status. The current scanner produces local technical research. Label it accordingly. Guardian reports apply to existing positions. AI research for any arbitrary symbol requires a new authenticated analysis endpoint before enabling that action. Show availability and the reason when a report cannot run.
2. **Manual paper order.** Open a draft from the selected stock, verify wallet and instrument, then enter direction, quantity and stop distance. Show estimated value, risk, data age and limit checks together. Distinguish opening a short from selling a holding. Require a separate review and explicit submit. Show the actual response and a link to the position or rejection. Never change the active wallet symbol or submit an order just by navigating.
3. **Automated paper entry.** Show wallet, symbol, supported strategy (EMA 9/21 today), interval, sizing rules, daily limits and exit behaviour in one setup view. Backtests and AI reports do not start automation. Preview the configuration, then start explicitly. In running mode show last evaluation, last decision, reason, open position and next check when known. Separate Pause entries, Stop automation and Emergency exit, and explain which exits remain enabled.

## Selling and traceability

Open a specific position from Portfolio. Show available quantity, pending sells, mark age, break-even and estimated net proceeds. Offer manual limit sale and automatic exit rules in separate tabs. Display any required loss approval with its exact quantity and price. Link the final outcome to the position history.

Show two distinct views. The guide explains M1 selection → M2 analysis → M3 decision → M4 execution → M5 monitoring → M6 activity. The event timeline shows only recorded calls, with time, module, action, outcome and reason. Guardian exits can start directly at M5. Never infer completed steps from guide order. Use the existing trace where available and show separate histories until the backend supplies a shared identifier.

## Data and rollout

1. **Consolidate navigation.** Keep current hash URLs as redirects or aliases. Preserve search, wallet, exchange, symbol, timeframe and scan selection on back navigation. Keep drafts separate from confirmed server state. Read shared balances and positions from the existing snapshot and events stream.
2. **Build the stock workspace.** Reuse market, scanner detail, signals and backtest queries. Key results by account, instrument, source and parameters. Cancel or ignore stale responses on symbol change. Clear private state on logout. Distinguish loading, empty, stale, disconnected, disabled and failed states.
3. **Split trading and exits.** Reuse paper and Guardian commands with existing request keys. Disable duplicate submissions and show server rejections inline. Refresh controls before enabling actions after a connection failure. Show all running automations even if new entries are disabled.
4. **Add missing capabilities separately.** Define the single-symbol AI report contract, provenance and cross-module tracing before showing new live states. Keep Dhan read-only. Add no broker order actions.
5. **Acceptance checks.** Test desktop and phone layouts, keyboard navigation, direct links, refresh and back navigation. Verify a symbol change cannot reuse another stock's report or order draft. Test blocked actions, missing controls, stale prices, pending loss approvals, duplicate clicks and owner/trader/viewer permissions. Confirm that reviewing a report, changing tabs or previewing a configuration never places an order.
