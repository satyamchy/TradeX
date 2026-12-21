# 1. Accounts and permissions

[Testing guide](../dhan-test.md) / [Data dictionary](../database.md)

A browser sends a username or email and password to POST /api/v1/auth/login. The controller checks bcrypt, creates a 24-hour session and sets an HttpOnly JWT cookie. The browser sends that cookie on API and WebSocket requests. The API also checks the exact Origin and X-TradeX header on writes. A session row is required even when the JWT is valid.

| Role | Access |
| --- | --- |
| OWNER | Manage other users and grants. Use the owner's own trading desk. |
| TRADER | Use one personal Dhan connection, trading simulations, research and activity. |
| VIEWER | Read only cash and unrealized P&L for DEMO and NSE for one assigned dashboard. Can manage own password and sign out. |

**User Management** creates accounts with a username, email, initial password, role and Active flag. Assign a dashboard only for a viewer. Expand an existing user to edit access. Changes revoke that user's sessions. You cannot edit your own access here. **Profile** changes the current password and signs out all sessions for the account. Signing out alone revokes the current session. There is no public signup.

**Settings** sends a client ID and token to POST /api/v1/broker. Dhan must return the same ID from its fund-limit response. TradeX encrypts both values and uses unique fingerprints to prevent reuse. Renewal requires the same client ID. No credential retrieval UI exists.

Trace the code from frontend/src/Auth.tsx and frontend/src/services/api.ts through backend/routes, config/auth_middleware.py, config/permissions.py and controller. Authentication lives in users, sessions and user_broker_accounts. A 401 means sign in again. A 403 can mean an untrusted origin or a missing permission. A 409 on broker setup can indicate a duplicate account. Do not share cookies, database URLs or tokens when debugging.
