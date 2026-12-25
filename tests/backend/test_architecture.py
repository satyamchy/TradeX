"""Architecture regressions. Run in the isolated backend created by tests/regression.py."""
import ast
from collections import Counter
from graphlib import TopologicalSorter
from importlib.util import resolve_name
from pathlib import Path

from fastapi import APIRouter
from fastapi.routing import APIWebSocketRoute
import pytest

from main import app, create_app


def application_sources():
    for path in Path(".").rglob("*.py"):
        if {"vendor", "migrations", "tests", ".venv"}.intersection(path.parts):
            continue
        if path.name.startswith("test_") or path.name in {"regression_plugin.py", "check_workspace_ui.py"}:
            continue
        yield path, ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path))


def reference(node):
    return ast.unparse(node).rsplit(".", 1)[-1]


def test_declarations_and_dependencies():
    errors = []
    for path, tree in application_sources():
        root = path.parts[0]
        aliases = {}
        for node in ast.walk(tree):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                for item in node.names:
                    aliases[item.asname or item.name] = item.name
                    package = node.module if isinstance(node, ast.ImportFrom) else item.name
                    top = (package or "").split(".")[0]
                    if top == "dhanhq" and "M4_execution" not in path.parts:
                        errors.append((path, "Dhan SDK"))
                    if root in ("modules", "models", "schemas") and top in ("routes", "controllers"):
                        errors.append((path, package))
                    if root in ("schemas", "models") and top == "modules":
                        errors.append((path, package))
                    if root == "modules" and top == "modules":
                        destination = package.split(".")[1:2]
                        if path.parts[1] in ("M4_execution", "M6_activity") and destination:
                            if destination[0] not in (path.parts[1], "M6_activity"):
                                errors.append((path, package))
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                bases = {aliases.get(reference(b), reference(b)) for b in node.bases}
                if bases & {"BaseModel", "Contract", "Strict", "Input"} and root != "schemas":
                    errors.append((path, node.name))
                if bases & {"Base", "DeclarativeBase"} and root != "models" and path.as_posix() != "config/database.py":
                    errors.append((path, node.name))
            if isinstance(node, ast.Call):
                name = aliases.get(reference(node.func), reference(node.func))
                allowed = {
                    "FastAPI": "main.py", "APIRouter": "routes", "create_engine": "config/database.py",
                    "load_dotenv": "config/settings.py", "Table": "models",
                }
                if name in allowed and allowed[name] not in (root, path.as_posix()):
                    errors.append((path, name))
                if root in ("routes", "controllers", "modules") and name in ("execute", "exec_driver_sql"):
                    errors.append((path, name))
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and root != "routes":
                for decorator in node.decorator_list:
                    if isinstance(decorator, ast.Call) and ast.unparse(decorator.func).split(".")[0] in ("app", "router"):
                        errors.append((path, node.name))
    assert not errors, errors


def test_import_graph_is_acyclic():
    sources = {".".join(path.with_suffix("").parts).removesuffix(".__init__"): (path, tree)
               for path, tree in application_sources()}
    graph = TopologicalSorter()
    for name, (path, tree) in sources.items():
        package = name if path.name == "__init__.py" else name.rpartition(".")[0]
        for node in tree.body:
            if isinstance(node, ast.ImportFrom):
                base = resolve_name("." * node.level + (node.module or ""), package)
                imports = [f"{base}.{item.name}" if f"{base}.{item.name}" in sources else base
                           for item in node.names]
            elif isinstance(node, ast.Import):
                imports = [item.name for item in node.names]
            else:
                continue
            graph.add(name, *(dep for dep in imports if dep in sources))
    graph.prepare()


def endpoints(router: APIRouter, prefix=""):
    for route in router.routes:
        included = getattr(route, "original_router", None)
        if included is not None:
            yield from endpoints(included, prefix + route.include_context.prefix)
        elif isinstance(route, APIWebSocketRoute):
            yield "WS", prefix + route.path
        else:
            for method in getattr(route, "methods", ()):
                yield method, prefix + route.path


@pytest.mark.parametrize("profile", ["desk", "pipeline", "m2"])
def test_unique_routes_and_profile_isolation(profile):
    application = app if profile == "desk" else create_app(profile)
    counts = Counter(endpoints(application.router))
    assert counts and max(counts.values()) == 1
    if profile == "desk":
        assert counts["WS", "/api/v1/events"] == 1
        assert ("GET", "/scanner") in counts
        assert application.openapi_url is None
        assert not any(path.startswith(("/m2", "/api/v1/automation", "/api/v1/orders", "/api/v1/paper/"))
                       for _, path in counts)
    else:
        assert ("POST", "/api/v1/command") not in counts


def test_modular_schema_is_idempotent(tmp_path):
    from config.database import create_engine_for_database
    from config.pipeline_database import initialize_database
    from sqlalchemy import inspect

    engine = create_engine_for_database(tmp_path / "pipeline.db")
    try:
        initialize_database(engine)
        tables = inspect(engine).get_table_names()
        assert {"users", "execution_orders", "analysis_jobs", "trade_decisions"}.issubset(tables)
        with engine.begin() as connection:
            connection.exec_driver_sql("CREATE TABLE retained (id INTEGER PRIMARY KEY)")
            connection.exec_driver_sql("INSERT INTO retained VALUES (7)")
        initialize_database(engine)
        with engine.connect() as connection:
            assert connection.exec_driver_sql("SELECT id FROM retained").scalar_one() == 7
        assert set(inspect(engine).get_table_names()) == set(tables) | {"retained"}
    finally:
        engine.dispose()


def test_activity_writer_and_read_only_connection(tmp_path):
    from models.activity_log import ActivityStore

    store = ActivityStore(tmp_path / "paper.db")
    store.start()
    try:
        assert store.ready.wait(timeout=5)
        with store.reader() as reader:
            assert reader.execute("SELECT count(*) FROM activity").fetchone()[0] == 0
            assert reader.execute("PRAGMA query_only").fetchone()[0] == 1
    finally:
        store.stop()
    assert not store.thread.is_alive()
