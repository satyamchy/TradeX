"""Build a typed desk research brief from a user-scoped scan."""
from schemas.m2_analysis_schema import M2AnalysisRequest
from schemas.m1_discovery_schema import StockDiscoveryResult
from models.scan import candidate_for_scan
from models.scan import Selection
from utils.nse_session import now_ist
from schemas.common_schema import CreateCandidatesRequest, Instrument
from schemas.selection_schema import InstrumentResolution
from modules.M1_stock_selection.service import StockSelectionService


class ResolvedStock:
    def __init__(self,row):
        self.row = row

    def resolve(self,symbol,exchange):
        if symbol!=self.row["symbol"] or exchange!="NSE":
            return None
        return InstrumentResolution(instrument=Instrument(symbol=symbol,exchange=exchange,
            analysis_ticker=symbol+".NS",security_id=self.row.get("securityId"),
            trading_symbol=symbol,segment="NSE_EQ"),mapping_source=self.row["provider"],
            resolved_at=now_ist())


def brief(row, now, mode=None):
    source = dict(row["discovery"])
    # Older scans stored some study fields only on the outer row.
    for group, keys in (("market_snapshot","company comparableDays"),
                        ("technical_indicators","trend previousHigh previousLow")):
        source[group] = {**{k:row.get(k) for k in keys.split()},**source[group]}
    discovery = StockDiscoveryResult.model_validate(source)
    if discovery.symbol != row["symbol"] or discovery.scan_id != row["scanId"]:
        raise ValueError("Scan identity mismatch")
    requested = mode or discovery.recommended_analysis_mode
    return M2AnalysisRequest(discovery=discovery,correlation_id=discovery.correlation_id,
        requested_at=now,analysis_mode="TECHNICAL" if requested=="STRATEGY_ONLY" else requested,
        candle_cache_reference=f"{discovery.scan_id}:{discovery.symbol}")


async def ensure_candidate(store,row):
    key = row["scanId"]
    with store.paper.transaction() as db:
        result_id, candidate = candidate_for_scan(db, row, key)
        if not candidate:
            selection = StockSelectionService(Selection(db,result_id),ResolvedStock(row))
            batch = await selection.create_candidates(CreateCandidatesRequest(
                selection_mode="MANUAL",symbols=[row["symbol"]],horizon=row["horizon"]),owner_id=store.paper.owner_id)
            if not batch.candidates:
                raise ValueError("Symbol rejected by M1")
            candidate = str(batch.candidates[0].candidate_id)
        return result_id,candidate
