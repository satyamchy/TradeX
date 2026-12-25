"""Desk tables. Cross-table references include user_id so IDs cannot cross accounts."""
from uuid import uuid4
from sqlalchemy import (Table, Column, String, Integer, Numeric, DateTime, JSON,
                        ForeignKey, ForeignKeyConstraint, UniqueConstraint, Index, func)
from sqlalchemy.dialects.postgresql import JSONB
from models.accounts import Base

doc = JSON().with_variant(JSONB(), "postgresql")


def owned(name, *fields):
    return Table(name, Base.metadata,
        Column("id", String(64), primary_key=True, default=lambda: uuid4().hex),
        Column("user_id", String(32), ForeignKey("users.id"), nullable=False, index=True),
        Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
        Column("updated_at", DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False),
        *fields)


def link(field, parent):
    return ForeignKeyConstraint(["user_id", field], [parent.c.user_id, parent.c.id])


def unique(*keys):
    return UniqueConstraint("user_id", *keys)


# Logical namespace used by the ledger. Preferences are in user_settings.
preferences = "preferences"
providers = owned("ai_providers", Column("state", doc, nullable=False), unique())
wallets = owned("paper_wallets", Column("name", String, nullable=False),
    Column("state", doc, nullable=False), unique("name"))
journeys = owned("journey_links", Column("symbol",String,nullable=False),Column("parent",String,nullable=False),
    Column("child",String,nullable=False),unique("symbol","child"),Index("journey_parent","user_id","symbol","parent"))
research_events = owned("research_events", Column("source", String, nullable=False),
    Column("wallet", String), Column("position_ref", String), Column("action", String),
    Column("symbol", String), Column("quantity", Integer), Column("price", Numeric),
    Column("pnl", Numeric), Column("details", doc, nullable=False),
    Index("research_by_symbol","user_id","symbol","created_at"))
events = owned("trading_events", Column("source", String, nullable=False),
    Column("wallet", String), Column("position_ref", String), Column("action", String),
    Column("symbol", String), Column("quantity", Integer), Column("price", Numeric),
    Column("pnl", Numeric), Column("details", doc, nullable=False),
    ForeignKeyConstraint(["user_id","wallet"], [wallets.c.user_id,wallets.c.name]),
    Index("events_by_wallet","user_id","source","wallet","created_at"),
    Index("events_by_position","user_id","position_ref","created_at"))
requests = owned("operation_requests", Column("operation", String, nullable=False),
    Column("request_key", String, nullable=False), unique("operation","request_key"))
guardian = owned("guardian_settings", Column("position_ref", String, nullable=False),
    Column("state", doc, nullable=False), unique("position_ref"))
logs = owned("activity_logs", Column("details", doc, nullable=False),
    Index("logs_by_user","user_id","created_at"))
runs = owned("scanner_runs", Column("status", String, nullable=False),
    Column("details", doc, nullable=False), unique("id"))
results = owned("scanner_results", Column("scan_id", String(64), nullable=False),
    Column("symbol", String, nullable=False), Column("ordinal", Integer, nullable=False),
    Column("metrics", doc, nullable=False), unique("scan_id","symbol"), unique("id"), link("scan_id",runs))
batches = owned("candidate_batches", Column("details", doc, nullable=False), unique("id"))
candidates = owned("stock_candidates", Column("batch_id", String(64), nullable=False),
    Column("result_id", String(64)), Column("instrument", doc, nullable=False),
    Column("input_delta", doc, nullable=False), unique("id"), unique("result_id"),
    link("batch_id",batches), link("result_id",results))
analyses = owned("stock_analyses", Column("candidate_id", String(64), nullable=False),
    Column("request_key", String, nullable=False), Column("status", String, nullable=False),
    Column("provider", String), Column("configuration", doc, nullable=False),
    Column("result", doc, nullable=True), Column("error_message", String),
    Column("attempts", Integer, nullable=False, default=1),
    Column("started_at", DateTime(timezone=True)), Column("completed_at", DateTime(timezone=True)),
    unique("request_key"), link("candidate_id", candidates))

sessions = owned("trading_sessions", Column("kind", String, nullable=False),
    Column("state", doc, nullable=False), unique("id"))
stock_journeys = Table("stock_journeys", Base.metadata,
    Column("journey_id", String(64), primary_key=True),
    Column("user_id", String(32), ForeignKey("users.id"), nullable=False),
    Column("session_id", String(64), nullable=False), link("session_id",sessions),
    Column("stock_id", String, nullable=False),
    Column("symbol", String, nullable=False),
    Column("stage", String, nullable=False), Column("decision", String, nullable=False),
    Column("score", Numeric), Column("reason", String),
    Column("entry", Numeric), Column("exit", Numeric), Column("pnl", Numeric),
    Column("order_ids", doc, nullable=False, default=list),
    Column("events", doc, nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    Column("updated_at", DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False),
    unique("journey_id"), Index("journey_session","user_id","session_id","created_at"),
    Index("journey_stock","user_id","stock_id","created_at"))


def journey_link():
    return ForeignKeyConstraint(["user_id","journey_id"], ["stock_journeys.user_id","stock_journeys.journey_id"])


orders = owned("desk_orders", Column("journey_id",String(64),nullable=False), journey_link(),
    Column("status",String,nullable=False), Column("details",doc,nullable=False), unique("id"))
positions = owned("desk_positions", Column("journey_id",String(64),nullable=False), journey_link(),
    Column("state",doc,nullable=False), unique("journey_id"))
