"""M1 validated scanner candidates and local technical research. No broker writes or LLM."""
from modules.M2_tradingagents.analysis.technical import technical_report
from models.scan import prior_analysis, candidate_for_scan, save_analysis
from uuid import uuid4
from datetime import datetime, timezone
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


async def analyse(store,row,review=None):
    key = f"screen:{row['scanId']}:{row['symbol']}"
    with store.paper.transaction() as db:
        existing = prior_analysis(db, key)
        if existing and existing.result and existing.status == "COMPLETED":
            return existing.result
        result_id, candidate = candidate_for_scan(db, row, key)
        if not candidate:
            selection = StockSelectionService(Selection(db,result_id),ResolvedStock(row))
            batch = await selection.create_candidates(CreateCandidatesRequest(
                selection_mode="MANUAL",symbols=[row["symbol"]],horizon=row["horizon"]),owner_id=store.paper.owner_id)
            if not batch.candidates:
                raise ValueError("Symbol rejected by M1")
            candidate = str(batch.candidates[0].candidate_id)
        started = datetime.now(timezone.utc)
        report_id = existing.id if existing else str(uuid4())
        try:
            direction,reports = technical_report(row)
            if review:
                reports["batchReview"] = review
            report = dict(id=report_id,direction=direction,reports=reports,provider="LOCAL_TECHNICAL")
        except (ValueError,TypeError,KeyError,ArithmeticError):
            report = None
        values = dict(candidate_id=candidate,status="COMPLETED" if report else "FAILED",
            provider="LOCAL_TECHNICAL",configuration={"profile":"SCREEN_TECHNICAL","version":1},
            attempts=(existing.attempts+1 if existing else 1),started_at=started,completed_at=datetime.now(timezone.utc),
            error_message=None if report else "Invalid technical inputs",result=report)
        db.event("research",None,row["scanId"],dict(module="M2",symbol=row["symbol"],scan_id=row["scanId"],
            analysis_id=report_id,action="Technical analysis",status=values["status"],output=report,
            provider="LOCAL_TECHNICAL",attempts=values["attempts"],error=values["error_message"]))
        from models.journey import append
        append(db, result_id, "Analysis", values["error_message"] or "Technical report", response=report)
        save_analysis(db, key, report_id, existing, values)
    if report is None:
        raise ValueError("Invalid technical inputs")
    return report
