"""Provider integrations and normalized analysis result contracts."""

__all__ = ["AIAnalysisService", "AnalysisProfileRegistry", "default_profile_registry"]


def __getattr__(name):
    if name == "AIAnalysisService":
        from .service import AIAnalysisService
        return AIAnalysisService
    if name in {"AnalysisProfileRegistry", "default_profile_registry"}:
        from . import profiles
        return getattr(profiles, name)
    raise AttributeError(name)
