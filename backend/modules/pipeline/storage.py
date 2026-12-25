"""Initialize a fresh modular SQLite database, or use the existing migration history."""

from pathlib import Path

from sqlalchemy import inspect
from sqlalchemy.engine import Engine

from app import db
from app.shared.database import Base


def initialize_database(engine: Engine) -> None:
    from modules.M2_tradingagents.jobs import models as jobs  # noqa: F401 - register ORM tables
    from modules.M2_tradingagents.analysis import models as research  # noqa: F401 - register ORM tables
    from modules.M3_decision_engine import models as decisions  # noqa: F401 - register ORM tables
    from modules.M4_execution import models as executions  # noqa: F401 - register ORM tables
    from modules.M5_position_monitoring import models as positions  # noqa: F401 - register ORM tables
    from modules.M1_stock_selection import models as candidates  # noqa: F401 - register ORM tables

    # Importing the tables above registers the six schemas on the shared metadata.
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
