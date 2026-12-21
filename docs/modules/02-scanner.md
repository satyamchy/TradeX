# 2. Stock scanner

[Testing guide](../dhan-test.md) / [Data dictionary](../database.md)

Open **Stock Scanner**. Automatic loads an index universe. Manual uses exact symbols you add. Hybrid combines the universe and manually added symbols. Watchlist requires a populated symbol list in the scanner. Choose Yahoo or Dhan, intraday or swing, and a 5- or 15-minute interval. A swing selection still uses intraday technical evidence.

Search by company or symbol, add a match or use Add exact symbol. Remove a chip with the remove button. Choose momentum, unusual volume or both. Review price, volume, turnover, RSI, price change, score, VWAP and sector filters. Weights distribute points across the score components. Inspect the displayed total and validation errors. Save a named profile to reuse these settings. Reset filters restores defaults without deleting saved profiles.

Run scanner starts one cancellable job for the desk. Stop scanner finishes the current batch. Refresh results reloads persisted results. The history menu reopens previous scans. Selected, Rejected and All filter the table. Search by stock, sector or reason, sort by headings and page through ten rows at a time.

Open a symbol to inspect its chart, signal conditions, comparable volume, sector return, support, resistance, EMA, ATR, MACD and points. Switch chart overlays. Missing data is different from a low score. Check the provider, bar time and freshness before interpreting a result. Charts use a compressed, per-user memory cache. The default maximum is 500 symbol/scan pairs for 60 minutes. Restart or eviction removes the candles. A fresh scan uses current data and cannot recreate an old chart.

Trace frontend/src/scanner and hooks/useScanner.ts through backend/app/desk/scanner/routes.py, service.py, providers.py, indicators.py, ranking.py and storage.py. The database keeps scanner_profiles, scanner_runs and scanner_results. No scan places an order.
