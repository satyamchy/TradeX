"""Translate the vendored M2 response into the decision engine's research contract."""

from dataclasses import replace
from pathlib import Path

from modules.M2_tradingagents.analysis.providers import PermanentProviderFailure, redact_report
from schemas.m2_analysis_run_schema import AnalysisProviderOutput, AnalysisProviderRequest


async def analyze_seed(request: AnalysisProviderRequest, *, data_dir: Path) -> AnalysisProviderOutput:
    from modules.M2_tradingagents import AnalysisRequest, M2Settings
    from modules.M2_tradingagents.service import TradingAgentsService
    from tradingagents import __version__

    profile = request.profile
    configured = M2Settings.from_env()
    settings = replace(
        configured, data_dir=data_dir / "seed_research", save_reports=profile.save_html_report,
        quick_provider=profile.quick_provider, quick_model=profile.quick_model,
        deep_provider=profile.deep_provider, deep_model=profile.deep_model,
    )
    result = await TradingAgentsService(settings).analyze_async(AnalysisRequest(
        symbol=request.instrument.symbol, exchange=request.instrument.exchange,
        security_id=request.instrument.security_id, analysis_profile=profile.key,
        analysis_date=request.analysis_date, analysts=list(profile.selected_analysts),
    ))
    if result.status != "COMPLETED":
        raise PermanentProviderFailure("Manual stock research failed after the configured M2 attempts")
    # M2 may override an upstream Buy with REVIEW after a data-source failure.
    direction = {"BUY": "BULLISH", "HOLD": "NEUTRAL", "SELL": "BEARISH"}.get(result.rating, "REVIEW")
    reports = result.research.model_dump(exclude_none=True)
    if result.final_decision:
        reports["portfolio_decision"] = result.final_decision
    artifacts = {"engine_analysis_id": result.analysis_id, "data_source": result.data_source}
    if result.report_path:
        artifacts["report_path"] = str(Path("seed_research") / result.report_path)
    return AnalysisProviderOutput(
        reported_tokens=result.reported_tokens, provider_version=__version__, source_rating=result.source_rating, direction=direction,
        quick_provider=result.llm.quick_provider, deep_provider=result.llm.deep_provider,
        quick_model=result.llm.quick_model, deep_model=result.llm.deep_model,
        reports={key: redact_report(value) for key, value in reports.items()},
        warnings=[redact_report(value) for value in result.warnings], report_artifacts=artifacts,
    )
