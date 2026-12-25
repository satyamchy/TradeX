# Discover troubleshooting and regression checks

See the [test runner guide and cleanup audit](../tests/README.md) for commands and report locations.

## Controls and Dhan

A missing watchlist or schedule route is a desk API problem. If several routes return 404 and controls are unavailable, check the frontend API origin and whether the backend predates the latest checkout. After active tasks have finished, stop the old server in its terminal, run `start.cmd` in the repository root and refresh the browser. The script builds the frontend before binding the port, so a failed bind can leave an old server serving new JavaScript.

The authenticated `GET /api/v1/auth/me` response must include four boolean controls. Missing controls keep entry and analysis actions disabled. Use Settings > Dhan connection or Orders & Funds > Broker sync to check account reads. A successful account sync does not establish access to candles, quotes or order writes. Broker writes are disabled and the dashboard never tests permissions by placing an order.

## Scanner requests

- `POST /api/v1/scanner/run` starts a scan. Opening Discover can restore an existing scan from the desk snapshot or history.
- For a running scan, `GET /api/v1/scanner/{id}/status` checks progress after the previous request finishes. Polling pauses on error and ends at a terminal status. Refresh results retries a failed request.
- `GET /api/v1/scanner/{id}/results` supplies the ranked rows. The browser filters and paginates them in groups of 50. Top stocks limits the ranked shortlist to 1 through 10. Manual picks are separate.
- Ranking uses completed provider candles and deterministic rules. Automatic matches need the common checks and at least one enabled strategy. EMA 50 above 200 needs 200 bars. Breakout requires a close above both the previous session high and the preceding 20-bar resistance.
- `POST /api/v1/scanner/forward-to-analysis` sends selected symbols for a local technical report. This scanner path does not use an LLM. Automatic forwarding remains opt-in.
