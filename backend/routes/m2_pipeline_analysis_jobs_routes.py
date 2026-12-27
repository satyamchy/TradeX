from fastapi import APIRouter, status
from controllers.m2_pipeline_analysis_jobs_controller import submit_analysis_job, get_analysis_job, get_analysis_result
from schemas.m2_job_schema import AnalysisJobView
from schemas.common_schema import AnalysisJobReceipt, AnalysisResult

router = APIRouter(prefix="/analysis", tags=["analysis"])
router.post("/jobs", response_model=AnalysisJobReceipt, status_code=status.HTTP_202_ACCEPTED)(submit_analysis_job)
router.get("/jobs/{analysis_id}", response_model=AnalysisJobView)(get_analysis_job)
router.get("/results/{analysis_id}", response_model=AnalysisResult)(get_analysis_result)
