# Short IDs for TradeX

Use five or six decimal digits for numbers people read and share. Start at 10000, stop at 999999 and never wrap. This gives 990,000 values per scope. Keep current keys during the rollout so saved links, trading history and active sessions continue to work.

| Record | Number shown | Scope and storage |
| --- | --- | --- |
| User | 10000 | Unique across users. Add a unique integer user_number. |
| Saved scanner profile | 10000 | Unique per user. Keep names as the main label. |
| Paper wallet and broker connection | DEMO, NSE or Dhan | Use existing names. No additional number needed. |
| Scanner run | 10000 | Unique per user. Keep scanner_runs.id for existing result and candidate links. |
| API request | 10000 | Only when needed for support. Pair the number with user and IST date, show the date alongside it and allocate per user per day. Preserve existing correlation IDs in logs. |
| Order, trade, event and analysis | Existing reference | Preserve broker references, trace relationships and module contracts. Use a symbol and timestamp in lists. |
| Session, approval and retry key | Hidden | Keep full values for authentication, approval matching and duplicate prevention. |

## Rollout

1. Count users, saved profiles, lifetime scans by user and peak daily request volume. Estimate time to 900,000 per scope. Skip additional request numbering if the existing timestamp and action are sufficient. Do not increase ID lengths by default.
2. Add nullable number columns, range checks and scoped unique indexes. Allocate from a database sequence or a transactional counter per scope. Never truncate UUIDs, use row counts, or recycle deleted numbers.
3. Backfill in creation order with the existing ID as a tie breaker. Reserve the backfill range before starting concurrent writes. Verify row counts, uniqueness, scope and foreign keys on SQLite and PostgreSQL before requiring numbers.
4. Return numbers alongside existing IDs. Display them in Profile, User Management, scan history and relevant activity views. Resolve lookups within the authenticated user's permitted scope. Test that two users can have the same scan number without seeing each other's data.
5. Keep the internal user key stable. The desk currently derives an activity owner from its hexadecimal prefix and reserves owner 1 for the legacy account. A future primary key conversion must persist this mapping first and migrate dashboard assignments, sessions, broker accounts, desk rows and embedded references together.
6. Test parallel creation, retries, deleted records, legacy URLs, the IST date boundary and exhaustion. Alert before capacity is reached. If a scope fills, retain the original reference and flag it for review without blocking trading or logging. Roll back by switching display and lookup to the existing keys while retaining assigned numbers.

This document proposes a migration only. It changes no stored IDs.
