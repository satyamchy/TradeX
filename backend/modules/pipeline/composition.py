"""Wire each public handoff to its module and account-specific providers."""

from __future__ import annotations
from dataclasses import dataclass
from typing import Any, Callable
from modules.M4_execution.gateways.trading_gateway import gateway_for_user
from modules.M2_tradingagents.jobs.service import AnalysisJobManager
from modules.M2_tradingagents.analysis.seed_store import ManualSeedStore
from modules.M2_tradingagents.analysis.service import AIAnalysisService
from modules.M3_decision_engine.repository import SqlAlchemyDecisionRepository
from modules.M3_decision_engine.service import DecisionEngineService
from modules.M4_execution.brokers import ExistingTradingGatewayAdapter
from modules.M4_execution.repository import SqlAlchemyExecutionRepository
from modules.M4_execution.service import ExecutionService
from modules.M5_position_monitoring.repository import SqlAlchemyTriggerRepository
from modules.M5_position_monitoring.service import PositionMonitoringService
from modules.M1_stock_selection.service import StockSelectionService
from app.shared.config import Settings, settings
from modules.M3_decision_engine.providers import (
    TradingGatewayAccountRiskProvider,
    TradingGatewayMarketDataProvider,
    build_strategy_policy,
)
from modules.M5_position_monitoring.provider import TradingGatewayConfirmedPositionProvider
from modules.M2_tradingagents.analysis.handoff import StockSelectionAnalysisWorkflow
from modules.M3_decision_engine.handoff import AnalysisDecisionWorkflow
from modules.M4_execution.handoff import DecisionExecutionWorkflow
from modules.M5_position_monitoring.exits import PositionExitWorkflow
from modules.M5_position_monitoring.handoff import ExecutionPositionWorkflow
from modules.pipeline.paper_trading import PaperTradingService, PaperTradingUnavailable


@dataclass
class PaperProviderFactories:
    """Composition hooks for real providers and deterministic integration fixtures."""

    gateway: Callable[[dict[str, Any]], Any] = gateway_for_user
    market_data: Callable[[Any], Any] = TradingGatewayMarketDataProvider
    account_risk: Callable[..., Any] | None = None
    confirmed_positions: Callable[..., Any] | None = None
    broker: Callable[[Any], Any] = ExistingTradingGatewayAdapter


class PaperTradingServiceFactory:
    """Build owner-scoped provider graphs from the one app session factory."""

    def __init__(
        self,
        *,
        sessions,
        job_manager: AnalysisJobManager,
        seeds: ManualSeedStore,
        candidates: StockSelectionService,
        analyses: AIAnalysisService,
        analysis_workflow: StockSelectionAnalysisWorkflow,
        config: Settings = settings,
        provider_factories: PaperProviderFactories | None = None,
    ):
        self._jobs = job_manager
        self._seeds = seeds
        self._candidates = candidates
        self._analyses = analyses
        self._analysis_workflow = analysis_workflow
        self._config = config
        self._providers = provider_factories or PaperProviderFactories()
        self._decisions = SqlAlchemyDecisionRepository(sessions)
        self._executions = SqlAlchemyExecutionRepository(sessions)
        self._triggers = SqlAlchemyTriggerRepository(sessions)

    def for_user(self, user: dict[str, Any]) -> "PaperTradingService":
        if self._config.trading_mode.strip().lower() != "paper" or self._config.live_trading_enabled:
            raise PaperTradingUnavailable("Paper workflow is disabled unless live trading remains off")
        gateway = self._providers.gateway(user)
        if str(getattr(gateway, "mode", "")).strip().lower() != "paper":
            raise PaperTradingUnavailable("The configured gateway is not in paper mode")
        owner_id = int(user["id"])
        market = self._providers.market_data(gateway)
        account_factory = self._providers.account_risk
        if account_factory is None:
            accounts = TradingGatewayAccountRiskProvider(
                gateway,
                owner_id=owner_id,
                market_data=market,
                pending_executions=self._executions,
                approved_intents=self._decisions,
                config=self._config,
            )
        else:
            accounts = account_factory(
                gateway=gateway,
                owner_id=owner_id,
                executions=self._executions,
                decisions=self._decisions,
                config=self._config,
            )
        position_factory = self._providers.confirmed_positions
        positions = (
            TradingGatewayConfirmedPositionProvider(gateway, owner_id=owner_id)
            if position_factory is None
            else position_factory(gateway=gateway, owner_id=owner_id)
        )
        policy = build_strategy_policy(self._config)
        decision_service = DecisionEngineService(
            analyses=self._analyses,
            candidates=self._candidates,
            market=market,
            accounts=accounts,
            repository=self._decisions,
            strategies={policy.key: policy},
        )
        broker = self._providers.broker(gateway)
        execution_service = ExecutionService(
            intents=decision_service,
            repository=self._executions,
            broker=broker,
            live_execution_allowed=False,
        )
        monitoring_service = PositionMonitoringService(triggers=self._triggers)
        decision_workflow = AnalysisDecisionWorkflow(self._analyses, decision_service)
        execution_workflow = DecisionExecutionWorkflow(decision_service, execution_service)
        position_workflow = ExecutionPositionWorkflow(
            execution_service, decision_service, monitoring_service, positions
        )
        exit_workflow = PositionExitWorkflow(decision_service, execution_workflow)
        return PaperTradingService(
            owner_id=owner_id,
            gateway=gateway,
            market=market,
            policy=policy,
            jobs=self._jobs,
            seeds=self._seeds,
            analyses=self._analyses,
            analysis_workflow=self._analysis_workflow,
            decision_service=decision_service,
            decision_workflow=decision_workflow,
            execution_service=execution_service,
            execution_workflow=execution_workflow,
            position_workflow=position_workflow,
            exit_workflow=exit_workflow,
        )
