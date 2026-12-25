from sqlalchemy import func, select

from models.analysis import AnalysisRunRecord as Analysis
from models.decision import DecisionRecord as Decision, OrderIntentRecord as Intent
from models.order import ExecutionOrderRecord as Order



def value(column, name):
    return func.json_extract(column, "$." + name)


def fill_query(owner, mode):
    return (select(Order.filled_quantity, Order.average_fill_price, Order.updated_at,
                   Order.tradeai_order_id, Intent.order_intent_id, Decision.analysis_id, Decision.strategy_key,
                   value(Intent.intent_json, "position_id").label("position"),
                   value(Intent.intent_json, "side").label("side"),
                   value(Intent.intent_json, "reference_price").label("reference"),
                   value(Intent.intent_json, "stop_loss").label("stop"),
                   value(Intent.intent_json, "target").label("target"),
                   value(Analysis.result_json, "quick_model").label("quick"),
                   value(Analysis.result_json, "deep_model").label("deep"),
                   value(Analysis.result_json, "confidence_score").label("confidence"))
            .select_from(Order).join(Intent, Order.order_intent_id == Intent.order_intent_id)
            .join(Decision, Intent.decision_id == Decision.decision_id)
            .outerjoin(Analysis, Analysis.analysis_id == Decision.analysis_id)
            .where(Order.owner_id == owner, Intent.owner_id == owner, Decision.owner_id == owner,
                   Order.execution_mode == mode, Order.filled_quantity > 0)
            .order_by(Order.updated_at, Order.tradeai_order_id))


def fills(session, owner, mode):
    return session.execute(fill_query(owner, mode))
