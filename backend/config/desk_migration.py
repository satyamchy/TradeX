"""Additive cutover. Never overwrite a migrated user's preferences or history."""

from sqlalchemy import inspect, select, Table, MetaData
from models.accounts import UserSettings
from models import trading as t
from app.command.journey_repository import scanned, event


def upgrade(conn):
    schema = inspect(conn)
    meta = MetaData()
    users = Table("users", meta, autoload_with=conn)
    settings = UserSettings.__table__
    missing = select(users).where(~users.c.id.in_(select(settings.c.user_id)))
    for user in conn.execute(missing).mappings():
        values = {k: user[k] for k in ("trading", "buying", "selling", "ai_analysis") if k in user}
        prefs = {}
        for name in ("user_broker_accounts", "desk_preferences", "scanner_profiles"):
            if not schema.has_table(name):
                continue
            table = Table(name, meta, autoload_with=conn, extend_existing=True)
            for row in conn.execute(select(table).where(table.c.user_id == user.id)).mappings():
                if name == "user_broker_accounts":
                    values.update({k: row[k] for k in ("token", "client", "token_hash", "client_hash")})
                elif name == "scanner_profiles":
                    prefs.setdefault("profiles", {})[row.name] = row.config
                elif row.name == "providers":
                    conn.execute(t.providers.insert().values(user_id=user.id, state=row.state))
                else:
                    prefs[row.name] = row.state
        for wallet in conn.execute(select(t.wallets).where(t.wallets.c.user_id == user.id)).mappings():
            from app.desk.ledger import WALLET_POLICY

            prefs["wallet_" + wallet.name] = {k: v for k, v in wallet.state.items() if k in WALLET_POLICY}
        conn.execute(settings.insert().values(user_id=user.id, preferences=prefs, **values))
    backfill(conn)


def backfill(conn):
    runs = select(t.runs).where(~t.runs.c.id.in_(select(t.sessions.c.id)))
    for run in conn.execute(runs).mappings():
        conn.execute(
            t.sessions.insert().values(
                id=run.id, user_id=run.user_id, kind="SCAN", state={}, created_at=run.created_at
            )
        )
        r, c, a = t.results, t.candidates, t.analyses
        query = (
            select(r, a.c.result, a.c.completed_at)
            .outerjoin(c, c.c.result_id == r.c.id)
            .outerjoin(a, a.c.candidate_id == c.c.id)
            .where(r.c.scan_id == run.id, r.c.user_id == run.user_id)
        )
        rows = {}
        for row in conn.execute(query).mappings():
            item = rows.setdefault(
                row.id,
                scanned(run.user_id, run.id, row.id, row.symbol, row.metrics, row.created_at.isoformat()),
            )
            item["created_at"] = row.created_at
            if row.result:
                item["stage"] = "Analysis"
                item["events"].append(
                    event(
                        "Analysis",
                        "Technical report",
                        (row.completed_at or row.created_at).isoformat(),
                        response=row.result,
                    )
                )
        if rows:
            conn.execute(t.stock_journeys.insert(), list(rows.values()))
