"""Compatibility imports. The implementation lives in app.api.v1.analysis_jobs."""

from app.api.v1.analysis_jobs import (
    router,
    submit_analysis_job,
    get_analysis_job,
    get_analysis_result,
)

__all__ = [
    "router",
    "submit_analysis_job",
    "get_analysis_job",
    "get_analysis_result",
]
