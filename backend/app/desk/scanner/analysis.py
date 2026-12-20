"""Use existing M1 candidate validation, M2 handoff, jobs and normalized results.
No graph, broker gateway, execution workflow or provider API is invoked.
"""
from datetime import datetime
from app.shared.database import Base,create_engine_for_database,create_session_factory
from app.trading.nse_session import now_ist
from modules.contracts import (AnalysisRequest,AnalysisDirection,CreateCandidatesRequest,
                               Instrument,ProviderName)
from modules.M1_stock_selection.repository import SqlAlchemyCandidateRepository
from modules.M1_stock_selection.schemas import InstrumentResolution
from modules.M1_stock_selection.service import StockSelectionService
from modules.M2_tradingagents.analysis.handoff import StockSelectionAnalysisWorkflow
from modules.M2_tradingagents.analysis.profiles import AnalysisProfileRegistry
from modules.M2_tradingagents.analysis.schemas import AnalysisProfile, AnalysisProviderOutput
from modules.M2_tradingagents.analysis.repository import SqlAlchemyAnalysisRunRepository
from modules.M2_tradingagents.analysis.service import AIAnalysisService
from modules.M2_tradingagents.jobs.repository import SqlAlchemyAnalysisJobRepository
from modules.M2_tradingagents.jobs.service import AnalysisJobManager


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


class TechnicalProvider:
    version = "local-technical-1"

    def __init__(self,store):
        self.store = store

    async def analyze(self,request):
        r = self.store.snapshot(request.candidate_id)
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
        return AnalysisProviderOutput(provider_version=self.version,direction=direction,reports=reports,
                                      report_artifacts={"screen":r})


async def analyse(store,row):
    owner = store.paper.owner_id
    engine = create_engine_for_database(store.paper.path)
    try:
        tables = [Base.metadata.tables[name] for name in ("candidate_batches","stock_candidates","analysis_jobs","analysis_runs")]
        Base.metadata.create_all(engine,tables=tables)
        sessions = create_session_factory(engine)
        candidates = StockSelectionService(SqlAlchemyCandidateRepository(sessions),ResolvedStock(row))
        jobs = AnalysisJobManager(SqlAlchemyAnalysisJobRepository(sessions))
        profile = AnalysisProfile(key="SCREEN_TECHNICAL",version="1",horizon=row["horizon"],
            selected_analysts=("market",),quick_provider="local",deep_provider="local",
            quick_model="technical",deep_model="technical",save_html_report=False)
        service = AIAnalysisService(jobs=jobs,repository=SqlAlchemyAnalysisRunRepository(sessions),
            candidates=candidates,profiles=AnalysisProfileRegistry([profile]),
            provider=TechnicalProvider(store),provider_name=ProviderName.LOCAL_TECHNICAL)
        key = f"screen:{row['scanId']}:{row['symbol']}"
        job = jobs.get_by_idempotency(key,owner_id=owner)
        if not job:
            batch = await candidates.create_candidates(CreateCandidatesRequest(
                selection_mode="MANUAL",symbols=[row["symbol"]],horizon=row["horizon"]),owner_id=owner)
            if not batch.candidates:
                raise ValueError("Symbol rejected by M1")
            candidate = batch.candidates[0].candidate_id
            store.snapshot(candidate,row)
            request = AnalysisRequest(candidate_id=candidate,provider=ProviderName.LOCAL_TECHNICAL,
                analysis_date=datetime.fromisoformat(row["timestamp"]).date(),horizon=row["horizon"],
                analysis_profile_key=profile.key,analysis_profile_version=profile.version,save_html_report=False)
            job = await StockSelectionAnalysisWorkflow(candidates,service).request_candidate_analysis(
                candidate,request,owner_id=owner,idempotency_key=key)
        result = await service.get_analysis(job.analysis_id,owner_id=owner)
        if not result:
            result = await service.run_analysis_job(job.analysis_id)
        return dict(id=str(result.analysis_id),direction=result.direction.value,
                    reports=result.reports,provider=result.provider.value)
    finally:
        engine.dispose()
