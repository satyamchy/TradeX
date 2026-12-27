from fastapi import APIRouter, status
from controllers.m3_pipeline_paper_trading_controller import start_workflow, get_workflow, advance_workflow, list_decisions, list_orders, reconcile_order, list_positions, reassess_position
from schemas.common_schema import DecisionResult, ExecutionResult
from schemas.workflow_schema import PaperPositionView, PaperReassessmentView, PaperWorkflowView

router = APIRouter(prefix="/paper", tags=["paper trading"])
router.post("/workflows", response_model=PaperWorkflowView, status_code=status.HTTP_202_ACCEPTED)(start_workflow)
router.get("/workflows/{analysis_id}", response_model=PaperWorkflowView)(get_workflow)
router.post("/workflows/{analysis_id}/advance", response_model=PaperWorkflowView)(advance_workflow)
router.get("/decisions", response_model=list[DecisionResult])(list_decisions)
router.get("/orders", response_model=list[ExecutionResult])(list_orders)
router.post("/orders/{order_id}/reconcile", response_model=ExecutionResult)(reconcile_order)
router.get("/positions", response_model=list[PaperPositionView])(list_positions)
router.post("/positions/{symbol}/reassess", response_model=PaperReassessmentView)(reassess_position)
