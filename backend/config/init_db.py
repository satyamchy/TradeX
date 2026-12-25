import os
from uuid import uuid4
from sqlalchemy import select, inspect
from config.database import connect
from models import trading  # noqa: F401 - register desk tables
from config.settings import validate
from models.accounts import Base, User, CONTROL_FIELDS
from schemas.accounts import Create
from app.shared.security import hash_password


def migrate_accounts(engine):
    """Create account tables and upgrade pre-timestamp installations in place."""
    with engine.begin() as conn:
        if conn.dialect.name == "postgresql":
            from sqlalchemy.schema import CreateTable, CreateIndex
            # Batch static model DDL over the Supabase pooler. New tables and
            # their access policies commit together or roll back together.
            conn.exec_driver_sql("SET LOCAL lock_timeout='10s'; SET LOCAL idle_in_transaction_session_timeout='45s'")
            conn.exec_driver_sql("SELECT pg_advisory_xact_lock(745820916)")
            existing = dict(conn.exec_driver_sql(
                "SELECT tablename,rowsecurity FROM pg_tables WHERE schemaname=current_schema()").all())
            supabase = conn.exec_driver_sql("SELECT to_regnamespace('auth') IS NOT NULL").scalar()
            exposed = set(conn.exec_driver_sql("""SELECT table_name FROM information_schema.table_privileges
                WHERE table_schema=current_schema() AND grantee IN ('anon','authenticated','PUBLIC')""").scalars())
            columns = set(conn.exec_driver_sql("""SELECT table_name,column_name FROM information_schema.columns
                WHERE table_schema=current_schema() AND column_name IN ('created_at','updated_at','trading','selling','buying','ai_analysis')""").all())
            statements = []
            for table in Base.metadata.sorted_tables:
                name = table.name
                if name not in existing:
                    statements.append(str(CreateTable(table).compile(conn)))
                    statements.extend(str(CreateIndex(idx).compile(conn)) for idx in table.indexes)
                else:
                    for stamp in ("created_at","updated_at"):
                        if (name,stamp) not in columns:
                            statements.append(f"ALTER TABLE {name} ADD COLUMN {stamp} TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP")
                if supabase and (not existing.get(name) or name in exposed):
                    statements.extend([f"ALTER TABLE {name} ENABLE ROW LEVEL SECURITY",
                        f"REVOKE ALL ON TABLE {name} FROM PUBLIC, anon, authenticated"])
            if "users" in existing:
                for field in CONTROL_FIELDS:
                    if ("users",field) not in columns:
                        statements.append(f"ALTER TABLE users ADD COLUMN {field} BOOLEAN NOT NULL DEFAULT TRUE")
            if statements:
                conn.exec_driver_sql(";\n".join(statements))
            return
        Base.metadata.create_all(conn)
        schema = inspect(conn)
        existing = {c["name"] for c in schema.get_columns("users")}
        for field in CONTROL_FIELDS:
            if field not in existing:
                conn.exec_driver_sql(f"ALTER TABLE users ADD COLUMN {field} BOOLEAN NOT NULL DEFAULT TRUE")
        for name in ("users","sessions","user_broker_accounts"):
            columns = {col["name"] for col in schema.get_columns(name)}
            for stamp in ("created_at","updated_at"):
                if stamp not in columns:
                    conn.exec_driver_sql(f"ALTER TABLE {name} ADD COLUMN {stamp} DATETIME")
                    conn.exec_driver_sql(f"UPDATE {name} SET {stamp}=CURRENT_TIMESTAMP")


def initialize(factory):
    validate()
    migrate_accounts(factory.kw["bind"])
    with factory.begin() as db:
        owner = db.scalar(select(User).filter_by(legacy=True))
        if owner is None:
            if db.scalar(select(User.id)):
                raise RuntimeError("Missing legacy owner, review database before proceeding")
            try:
                data = Create(username=os.environ["OWNER_USERNAME"], email=os.environ["OWNER_EMAIL"],
                              password=os.environ["OWNER_PASSWORD"], role="OWNER")
            except Exception:
                raise RuntimeError("Invalid first owner environment variables") from None
            owner = User(id=uuid4().hex, username=data.username.lower(), email=data.email.lower(),
                         password_hash=hash_password(data.password), role="OWNER", legacy=True)
            db.add(owner)
            db.flush()



if __name__ == "__main__":
    from app.desk.worker import single_worker, LedgerBusy
    factory = connect()
    try:
        with single_worker(factory.kw["bind"]):
            initialize(factory)
    except LedgerBusy as exc:
        raise SystemExit(str(exc)) from None
    print("Account and trading tables verified.")
