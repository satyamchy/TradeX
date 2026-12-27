# Public desk endpoint matrix

Run 1798399179619805300 exercised 61 documented HTTP operations, the scanner redirect and the authenticated WebSocket. All 63 had a successful response, redirect or handshake. No operations were skipped. The optional pipeline and standalone preview are separate profiles and are excluded from the desk inventory.

Observed codes and maximum milliseconds are from the isolated full run. The final columns record additional authenticated probes in a separate disposable database. A dash indicates that the probe did not apply or was not performed. An observed success does not certify every role, input permutation, business branch or response field. The WS handshake was verified separately from HTTP timings.

| Method and path | Coverage | Observed codes | HTTP calls | Max ms | Wrong origin / header | Missing body / broken JSON | Missing / invalid query |
|---|---|---|---:|---:|---|---|---|
| GET /api/v1/activity | Success | 200, 401 | 4 | 37.61 | - / - | - / - | - / - |
| GET /api/v1/agents | Success | 200, 401 | 2 | 82.43 | - / - | - / - | - / - |
| GET /api/v1/auth/me | Success | 200, 401 | 22 | 42.79 | - / - | - / - | - / - |
| GET /api/v1/command/sessions | Success | 200, 401, 422 | 3 | 33.92 | - / - | - / - | - / 422 |
| GET /api/v1/guardian | Success | 200, 401 | 5 | 47.31 | - / - | - / - | - / - |
| GET /api/v1/guardian/history | Success | 200, 401, 422 | 3 | 38.31 | - / - | - / - | 422 / - |
| GET /api/v1/health | Success | 200, 401 | 4 | 38.03 | - / - | - / - | - / - |
| GET /api/v1/journeys | Success | 200, 401, 422 | 3 | 40.64 | - / - | - / - | - / 422 |
| GET /api/v1/notifications | Success | 200, 401 | 2 | 43.19 | - / - | - / - | - / - |
| GET /api/v1/outcomes | Success | 200, 401 | 3 | 44.61 | - / - | - / - | - / - |
| GET /api/v1/providers | Success | 200, 401 | 3 | 82.71 | - / - | - / - | - / - |
| GET /api/v1/scanner/history | Success | 200, 401 | 2 | 37.89 | - / - | - / - | - / - |
| GET /api/v1/scanner/profiles | Success | 200, 401 | 2 | 39.99 | - / - | - / - | - / - |
| GET /api/v1/scanner/strategies | Success | 200, 401 | 2 | 37.11 | - / - | - / - | - / - |
| GET /api/v1/scanner/universes | Success | 200, 401 | 2 | 38.84 | - / - | - / - | - / - |
| GET /api/v1/scanner/{key}/results | Success | 200, 401 | 20 | 79.55 | - / - | - / - | - / - |
| GET /api/v1/scanner/{key}/results/{symbol} | Success | 200, 401 | 2 | 111.3 | - / - | - / - | - / - |
| GET /api/v1/scanner/{key}/status | Success | 200, 401 | 20 | 44.05 | - / - | - / - | - / - |
| GET /api/v1/schedule | Success | 200, 401 | 2 | 32.93 | - / - | - / - | - / - |
| GET /api/v1/snapshot | Success | 200, 401, 403 | 10 | 62.01 | - / - | - / - | - / - |
| GET /api/v1/stocks/search | Success | 200, 401, 422 | 3 | 83.41 | - / - | - / - | 422 / - |
| GET /api/v1/strategies | Success | 200, 401 | 2 | 37.35 | - / - | - / - | - / - |
| GET /api/v1/strategy-settings | Success | 200, 401 | 2 | 38.31 | - / - | - / - | - / - |
| GET /api/v1/timeline | Success | 200, 401, 422 | 10 | 279.03 | - / - | - / - | - / 422 |
| GET /api/v1/users | Success | 200, 401, 403 | 3 | 40.23 | - / - | - / - | - / - |
| GET /api/v1/watchlist | Success | 200, 401 | 2 | 37.0 | - / - | - / - | - / - |
| GET /scanner | Success | 307 | 1 | 18.11 | - / - | - / - | - / - |
| POST /api/v1/agents | Success | 200, 401, 403, 422 | 6 | 51.21 | 403 / 403 | 422 / 422 | - / - |
| POST /api/v1/auth/controls | Success | 200, 401, 403, 422 | 10 | 53.09 | 403 / 403 | 422 / 422 | - / - |
| POST /api/v1/auth/login | Success | 200, 401, 403, 422, 429 | 70 | 1031.05 | 403 / 403 | 422 / 422 | - / - |
| POST /api/v1/auth/logout | Success | 200, 401, 403 | 5 | 45.83 | 403 / 403 | - / - | - / - |
| POST /api/v1/auth/password | Success | 200, 401, 403, 422 | 6 | 1052.52 | 403 / 403 | 422 / 422 | - / - |
| POST /api/v1/backtest | Success | 200, 401, 403, 422 | 6 | 308.68 | 403 / 403 | 422 / 422 | - / - |
| POST /api/v1/broker | Success | 200, 400, 401, 403, 409, 422 | 11 | 82.02 | 403 / 403 | 422 / 422 | - / - |
| POST /api/v1/broker/environment | Success | 200, 401, 403 | 4 | 61.78 | 403 / 403 | - / - | - / - |
| POST /api/v1/broker/refresh | Success | 200, 401, 403 | 4 | 50.34 | 403 / 403 | - / - | - / - |
| POST /api/v1/command | Success | 200, 401, 403, 409, 422 | 19 | 110.9 | 403 / 403 | 422 / 422 | - / - |
| POST /api/v1/command/advance | Success | 200, 401, 403 | 9 | 140.4 | 403 / 403 | - / - | - / - |
| POST /api/v1/command/backtest | Success | 200, 401, 403, 422 | 6 | 3731.59 | 403 / 403 | 422 / 422 | - / - |
| POST /api/v1/compare | Success | 200, 401, 403, 409, 422 | 7 | 708.03 | 403 / 403 | 422 / 422 | - / - |
| POST /api/v1/guardian | Success | 200, 401, 403, 409, 422 | 10 | 71.09 | 403 / 403 | 422 / 422 | - / - |
| POST /api/v1/horizon | Success | 200, 401, 403, 422 | 6 | 78.08 | 403 / 403 | 422 / 422 | - / - |
| POST /api/v1/m2/analysis | Success | 200, 401, 403, 422 | 6 | 182.11 | 403 / 403 | 422 / 422 | - / - |
| POST /api/v1/market | Success | 200, 401, 403, 422 | 8 | 411.68 | 403 / 403 | 422 / 422 | - / - |
| POST /api/v1/monitor/refresh | Success | 200, 401, 403 | 4 | 58.3 | 403 / 403 | - / - | - / - |
| POST /api/v1/notifications | Success | 200, 401, 403, 422 | 6 | 94.93 | 403 / 403 | 422 / 422 | - / - |
| POST /api/v1/paper | Success | 200, 401, 403, 422 | 17 | 397.19 | 403 / 403 | 422 / 422 | - / - |
| POST /api/v1/providers | Success | 200, 401, 403, 422 | 6 | 55.17 | 403 / 403 | 422 / 422 | - / - |
| POST /api/v1/quotes | Success | 200, 401, 403, 422, 429, 503 | 10 | 46.95 | 403 / 403 | 422 / 422 | - / - |
| POST /api/v1/receipt | Success | 200, 401, 403, 422 | 6 | 58.69 | 403 / 403 | 422 / 422 | - / - |
| POST /api/v1/research | Success | 200, 401, 403, 409, 422 | 8 | 309.75 | 403 / 403 | 422 / 422 | - / - |
| POST /api/v1/scan | Success | 200, 401, 403, 422 | 6 | 275.18 | 403 / 403 | 422 / 422 | - / - |
| POST /api/v1/scanner/forward-to-analysis | Success | 200, 401, 403, 422 | 8 | 245.77 | 403 / 403 | 422 / 422 | - / - |
| POST /api/v1/scanner/profiles | Success | 200, 401, 403, 422 | 7 | 48.88 | 403 / 403 | 422 / 422 | - / - |
| POST /api/v1/scanner/run | Success | 200, 401, 403, 409, 422 | 28 | 181.22 | 403 / 403 | 422 / 422 | - / - |
| POST /api/v1/scanner/{key}/stop | Success | 200, 401, 403 | 4 | 34.36 | 403 / 403 | - / - | - / - |
| POST /api/v1/schedule | Success | 200, 401, 403, 422 | 6 | 49.62 | 403 / 403 | 422 / 422 | - / - |
| POST /api/v1/signals | Success | 200, 401, 403, 422 | 8 | 360.36 | 403 / 403 | 422 / 422 | - / - |
| POST /api/v1/strategy-settings | Success | 200, 401, 403, 422 | 6 | 56.86 | 403 / 403 | 422 / 422 | - / - |
| POST /api/v1/users | Success | 200, 401, 403, 422 | 13 | 573.14 | 403 / 403 | 422 / 422 | - / - |
| POST /api/v1/users/{uid} | Success | 200, 401, 403, 422 | 7 | 55.67 | 403 / 403 | 422 / 422 | - / - |
| POST /api/v1/watchlist | Success | 200, 401, 403, 422 | 6 | 42.08 | 403 / 403 | 422 / 422 | - / - |
| WS /api/v1/events | Success | 101, 4401 | - | - | - / - | - / - | - / - |
