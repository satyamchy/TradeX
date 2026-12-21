# 3. Candidate selection and analysis

[Testing guide](../dhan-test.md) / [Data dictionary](../database.md)

In scanner results, choose eligible shortlisted rows and click **Analyse selected**. Select matches uses eligible rows in the current filter. Auto-forward takes the configured number of qualifying matches after the scan, subject to data freshness. Rejected, unavailable and already analysed rows are excluded. If a row is expired, rescan.

The scanner validates the symbol through the M1 stock selection service. A submitted stock belongs to a candidate batch. Its candidate links to the exact scanner result. The desk's LOCAL_TECHNICAL analysis compares EMA 9 and 21, close versus VWAP, and Supertrend direction. Agreement yields bullish or bearish. Other combinations yield neutral. The report includes market context, participation, structure and limitations. Open the row to see its analysis ID and reports.

The scanner stores one report per request key and reads it by joining the candidate and result. Retries reuse the same logical request. A saved report is historical evidence. It is not an instruction to execute a position. The separate TradingAgents CLI and optional LLM providers are outside this dashboard path.

Trace backend/app/desk/scanner/service.py forward, analysis.py and storage.py Selection. Inspect candidate_batches, stock_candidates and stock_analyses. If forwarding fails, inspect the stage, symbol resolution, freshness, failure message and cached profile. A local technical report requires no external LLM key.
