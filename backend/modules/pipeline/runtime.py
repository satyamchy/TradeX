"""Module services and workers created during FastAPI startup."""

import asyncio
from modules.M6_activity import events
from modules.M6_activity.store import ActivityStore
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI

from app.auth import ensure_admin
from modules.M2_tradingagents.jobs.repository import SqlAlchemyAnalysisJobRepository
from modules.M2_tradingagents.jobs.service import AnalysisJobManager, AnalysisJobWorker
from modules.M2_tradingagents.analysis.profiles import default_profile_registry
from modules.M2_tradingagents.analysis.providers import AnalysisProvider, TradingAgentsProvider
from modules.M2_tradingagents.analysis.repository import SqlAlchemyAnalysisRunRepository
from modules.M2_tradingagents.analysis.seed_store import ManualSeedStore
from modules.M2_tradingagents.analysis.service import AIAnalysisService
from modules.M1_stock_selection.instrument_master import LocalNseInstrumentResolver
from modules.M1_stock_selection.repository import SqlAlchemyCandidateRepository
from modules.M1_stock_selection.service import StockSelectionService
from app.shared.config import settings
from app.shared.database import create_engine_for_database, create_session_factory
from modules.M2_tradingagents.analysis.handoff import StockSelectionAnalysisWorkflow
from modules.pipeline.composition import PaperProviderFactories, PaperTradingServiceFactory
from modules.pipeline.storage import initialize_database


def module_lifespan(analysis_provider: AnalysisProvider | None, paper_provider_factories: PaperProviderFactories | None):
    app_settings = settings

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app_settings.validate_runtime()
        engine = create_engine_for_database(app_settings.database_path)
        initialize_database(engine)
        sessions = create_session_factory(engine)
        manager = AnalysisJobManager(SqlAlchemyAnalysisJobRepository(sessions))
        instrument_master_path = Path(app_settings.instrument_master_path).expanduser()
        if not instrument_master_path.is_absolute():
            instrument_master_path = Path(__file__).resolve().parents[2] / instrument_master_path
        candidates = SqlAlchemyCandidateRepository(sessions)
        resolver = LocalNseInstrumentResolver(instrument_master_path)
        stock_selection_service = StockSelectionService(candidates, resolver)
        provider = analysis_provider or TradingAgentsProvider(
            data_root=app_settings.tradingagents_data_dir,
            environment=f"{app_settings.app_env}-{app_settings.trading_mode}",
        )
        analysis_service = AIAnalysisService(
            jobs=manager,
            repository=SqlAlchemyAnalysisRunRepository(sessions),
            candidates=stock_selection_service,
            profiles=default_profile_registry(app_settings),
            provider=provider,
        )
        stock_selection_analysis_workflow = StockSelectionAnalysisWorkflow(
            stock_selection_service,
            analysis_service,
        )
        paper_trading_service_factory = PaperTradingServiceFactory(
            sessions=sessions,
            job_manager=manager,
            seeds=ManualSeedStore(candidates, resolver),
            candidates=stock_selection_service,
            analyses=analysis_service,
            analysis_workflow=stock_selection_analysis_workflow,
            config=app_settings,
            provider_factories=paper_provider_factories,
        )
        worker = AnalysisJobWorker(manager, analysis_service.handle_job)
        app.state.db_engine = engine
        app.state.db_session_factory = sessions
        app.state.analysis_job_manager = manager
        app.state.stock_selection_service = stock_selection_service
        app.state.analysis_service = analysis_service
        app.state.stock_selection_analysis_workflow = stock_selection_analysis_workflow
        app.state.paper_trading_service_factory = paper_trading_service_factory
        app.state.analysis_job_worker = worker
        ensure_admin()

        activity = ActivityStore.open(engine.url.database)
        app.state.activity_store = activity
        activity_token = events.install(activity)
        runner = None
        try:
            await worker.start()
            if app_settings.legacy_paper_automation:
                from app.harness import get_automation_runner

                runner = get_automation_runner()
                await runner.start()
            else:
                from app.market.nse_public import load_holidays

                await load_holidays()
            yield
        finally:
            if runner is not None:
                await runner.stop()
            await worker.stop()
            events.restore(activity_token)
            if activity is not None:
                await asyncio.to_thread(activity.stop)
            engine.dispose()

    return lifespan
