from fastapi import APIRouter, status
from controllers.m1_pipeline_stock_selection_controller import create_candidates, list_candidates, get_candidate
from schemas.common_schema import Candidate, CandidateBatch

router = APIRouter(prefix="/stock-selection/candidates", tags=["stock selection"])
router.post("", response_model=CandidateBatch, status_code=status.HTTP_201_CREATED)(create_candidates)
router.get("", response_model=list[Candidate])(list_candidates)
router.get("/{candidate_id}", response_model=Candidate)(get_candidate)
