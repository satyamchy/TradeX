"""Initialize a fresh modular SQLite database, or use the existing migration history."""

from pathlib import Path

from sqlalchemy import inspect
from sqlalchemy.engine import Engine

from models import pipeline_account as db
from config.database import Base


def initialize_database(engine: Engine) -> None:

    # Both API profiles use their original, separate metadata registries.
    from models import analysis, analysis_job, candidate, decision, order, position_trigger  # noqa: F401

    with engine.begin() as connection:
        connection.exec_driver_sql("BEGIN IMMEDIATE")
        tables = set(inspect(connection).get_table_names())
        if "tradex_schema" in tables:
            version = connection.exec_driver_sql("SELECT version FROM tradex_schema").scalar_one()
            if version != 1:
                raise RuntimeError(f"Unsupported modular database version {version}")
            return
        if not tables:
            schema = Path(__file__).with_name("account_schema.sql").read_text(encoding="utf-8")
            for statement in schema.split(";"):
                if statement.strip():
                    connection.exec_driver_sql(statement)
            Base.metadata.create_all(connection)
            connection.exec_driver_sql("CREATE TABLE tradex_schema (version INTEGER PRIMARY KEY)")
            connection.exec_driver_sql("INSERT INTO tradex_schema VALUES (1)")
            return
    # Historical databases retain their own schema authority and backup process.
    db.init_db()
