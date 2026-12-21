# Proposed live trading controls

**Design only. No live execution is enabled or wired into this dashboard.** The working Dhan adapter reads books and market data. The two wallets simulate fills. Changing an environment flag does not turn the dashboard into an order gateway. Never test real orders by repointing the paper buttons.

## Separate the decisions

The future UI should display the execution mode, account alias, price timestamp and permission state on every ticket. Default to paper after login, restart, token renewal or broker account change. A deployment-level switch may disable execution for everyone. It cannot arm anyone's account. Only the authenticated OWNER or TRADER can arm their own eligible account. An administrator may revoke eligibility but cannot enable another user's trading. A viewer has no execution controls.

| Proposed control | When enabled | When disabled |
| --- | --- | --- |
| Live trading | Require recent authentication and a short-lived server grant for this user and broker. | Revoke the grant and block all new live submissions, including queued work. |
| Allow buys | Allow review of a buy ticket within configured limits. | Reject new buys, including agent buys. Warn that a short position may require a buy to close. |
| Allow sells | Allow review of a sell ticket within configured limits. | Reject new sells, including agent sells. Warn that a long position may require a sell to close. |
| Agent mode | Choose off, analysis only, or propose for manual review. Autonomous orders require a later release and explicit, expiring consent. | Stop scheduling new agent work and invalidate pending proposals. Market data can remain visible. |
| Stop new orders | Immediate backend revocation overrides every other control. | Re-enabling requires a new authenticated grant. No queued order resumes automatically. |

A disabled switch never automatically cancels an accepted broker order or closes a position. Show open orders and exposure prominently, even with execution off. A broker cancellation and a position exit are distinct operations with separate confirmations. Users must be able to manage existing exposure directly through Dhan if TradeX is unavailable. Never label a local pause as a broker-side kill switch.

## Execution boundary for a later implementation

~~~mermaid
flowchart TD
    A[Manual ticket or agent proposal] --> B{Paper or live?}
    B -->|Paper| P[Simulate and label paper]
    B -->|Live| C{Deployment permits execution?}
    C -->|No| X[Block and audit]
    C -->|Yes| D{Session, own account, fresh consent and side allowed?}
    D -->|No| X
    D -->|Yes| E{Fresh data, limits, funds, position and price checks?}
    E -->|No| X
    E -->|Yes| F[Show final ticket and obtain explicit approval]
    F --> G[Recheck permissions and reserve unique order reference]
    G --> H[Single broker submission]
    H --> I[Reconcile with Dhan orders and fills]
    I --> J{State known?}
    J -->|No| K[Freeze retries and alert user]
    J -->|Yes| L[Display actual status and remaining exposure]
~~~

Proposed storage for that release should include a per-account execution policy, expiring approvals, a durable live order journal and separate broker fills linked by order ID. Never reconstruct live exposure from paper events. A BUY can close a short and a SELL can open a short, so also distinguish opening exposure from reducing it. The server must cap size, order value, daily loss and frequency. Never allow an LLM to change limits, mint approvals or call Dhan directly.

## Testing sequence before any real order

1. Complete the [read-only Dhan and paper test](dhan-test.md). Verify no change to the broker order book attributable to TradeX.
2. Use a fake broker that records requests. Exercise every combination of role, account, mode, side, agent setting, revocation and expired session. Assert zero writes whenever any required permission is absent.
3. Inject duplicate clicks, two tabs, stale marks, insufficient funds, partial fills, rejections, rate limits, server restarts and a timeout after submission. Reconcile an unknown status before any retry. Revoke the grant while a proposal is pending and verify no order leaves.
4. Run in shadow mode with actual quotes. Record proposals only. Check ticker, exchange, quantity, order side, product, fees and instrument ID against Dhan. Require a durable audit and independent review of failure handling.
5. Before considering a live release, verify current broker permissions, market rules and the backend's outbound network configuration against [Dhan IP guidance](https://dhan.co/support/platforms/dhanhq-api/could-you-please-disable-ip-whitelisting-for-my-account-or-provide-an-alternative-solution-that-would-allow-api-access-from-a-dynamic-ip/). Confirm broker-side controls and recovery procedures directly with Dhan. A real-order test can lose money and requires separate authorization. Keep agent execution disabled while reviewing manual execution.
