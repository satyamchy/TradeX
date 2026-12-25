"""M1 validated scanner candidates and local technical research. No broker writes or LLM."""
from uuid import uuid4
from datetime import datetime, timezone
from models import trading as t
from .storage import Selection
from app.trading.nse_session import now_ist
from modules.contracts import AnalysisDirection, CreateCandidatesRequest, Instrument
from modules.M1_stock_selection.schemas import InstrumentResolution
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


def technical_report(r):
    bullish = r["ema9"]>r["ema21"] and r["price"]>r["vwap"] and r["trend"]==1
    bearish = r["ema9"]<r["ema21"] and r["price"]<r["vwap"] and r["trend"]==-1
    direction = AnalysisDirection.BULLISH if bullish else AnalysisDirection.BEARISH if bearish else AnalysisDirection.NEUTRAL
    spread = 100*(r["price"]/r["vwap"]-1)
    reports = {
        "market":f"{r['symbol']} · {r['minutes']}m · {r['timestamp']} · {r['freshness']}. "
                 f"Close {spread:+.2f}% vs VWAP. EMA spread ₹{r['ema9']-r['ema21']:.2f}. "
                 f"Supertrend {'up' if r['trend']==1 else 'down'}. Direction needs all three to agree.",
        "participation":f"Volume {r['relativeVolume']:.2f}× the same-time average of {r['comparableDays']} sessions. "
                        f"RSI {r['rsi']:.1f}. ATR ₹{r['atr']:.2f}.",
        "structure":f"Prior 20-bar support ₹{r['support']:.2f}, resistance ₹{r['resistance']:.2f}. "
                    f"Previous session range ₹{r['previousLow']:.2f}–₹{r['previousHigh']:.2f}.",
        "scope":"Intraday technical snapshot only. No daily swing confirmation." if r["horizon"]=="SWING"
                else "Research snapshot only. Recheck freshness before further review."
    }
    return direction.value,reports


async def analyse(store,row):
    key = f"screen:{row['scanId']}:{row['symbol']}"
    with store.paper.transaction() as db:
        existing = db.conn.execute(db.query(t.analyses).where(t.analyses.c.request_key==key)).mappings().first()
        if existing and existing.result and existing.status=="COMPLETED":
            return existing.result
        result_id = db.conn.scalar(db.query(t.results,t.results.c.id).where(
            t.results.c.scan_id==row["scanId"],t.results.c.symbol==row["symbol"]))
        if not result_id:
            raise KeyError(key)
        candidate = db.conn.scalar(db.query(t.candidates,t.candidates.c.id).where(t.candidates.c.result_id==result_id))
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
        from app.command.journey_repository import append
        append(db, result_id, "Analysis", values["error_message"] or "Technical report", response=report)
        if existing:
            db.put(t.analyses,{"request_key":key},**values)
        else:
            db.add(t.analyses,id=report_id,request_key=key,**values)
    if report is None:
        raise ValueError("Invalid technical inputs")
    return report
