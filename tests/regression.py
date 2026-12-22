import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from cryptography.fernet import Fernet

tests = Path(__file__).resolve().parent
root = tests.parent
mode = sys.argv[1] if len(sys.argv) > 1 else "all"
if mode not in "all backend frontend api e2e quality".split():
    raise SystemExit("Unknown suite")
start = time.time()
out = tests / "reports" / str(time.time_ns())
out.mkdir(parents=True)
env = {
    k: v
    for k, v in os.environ.items()
    if k.upper()
    in "PATH SYSTEMROOT WINDIR TEMP TMP USERPROFILE APPDATA LOCALAPPDATA COMSPEC PATHEXT HOME PROGRAMFILES PROGRAMFILES(X86) CI TRADEX_MAX_MS".split()
}
env.update(
    PYTHON_DOTENV_DISABLED="1", REPORT_DIR=str(out), PYTHONUTF8="1", APP_ENV="test"
)
errors = []
py = sys.executable
front = root / "frontend"


def run(name, cwd, *cmd):
    print(name, flush=True)
    with (out / (name + ".log")).open("w") as log:
        try:
            code = subprocess.call(
                cmd, cwd=cwd, env=env, stdout=log, stderr=-2, timeout=900
            )
        except (OSError, subprocess.TimeoutExpired) as e:
            print(e, file=log)
            code = 1
    if code:
        errors.append(name)


def node(name, *args):
    cwd = front if name == "build" else ui
    run(name, cwd, "node", front / "node_modules" / args[0], *args[1:])


with (
    tempfile.TemporaryDirectory() as tmp,
    tempfile.TemporaryDirectory(dir=front, prefix=".regression-") as staging,
):
    # Preserve component-relative imports and resolve Node packages from frontend.
    ui = Path(staging)
    if mode in ("all", "frontend", "quality", "e2e"):
        shutil.copytree(front / "src", ui / "src")
        for filename in ("vite.config.ts", "tsconfig.json", "package.json", "index.html"):
            shutil.copy2(front / filename, ui)
        shutil.copytree(tests / "frontend", ui, dirs_exist_ok=True)
    base = Path(tmp)
    back = base / "backend"
    shutil.copytree(
        root / "backend",
        back,
        ignore=shutil.ignore_patterns(
            ".venv",
            ".env*",
            "__pycache__",
            "*.db*",
            "*.sqlite*",
            "logs",
            "*.lock",
            "data",
            ".pytest_cache",
            ".ruff_cache",
        ),
    )
    # Module fixtures and documentation checks expect package-relative paths.
    shutil.copytree(
        tests / "backend",
        back,
        dirs_exist_ok=True,
        ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"),
    )
    env.update(
        TRADEX_LEDGER=str(base / "wallet.db"),
        DATABASE_URL="sqlite:///" + (base / "auth.db").as_posix(),
    )
    env["VITE_API_ORIGIN"] = ""
    if mode != "quality" and mode != "frontend":
        node(
            "build",
            "vite/bin/vite.js",
            "build",
            "--configLoader",
            "native",
            "--outDir",
            str(base / "frontend/dist"),
        )
    if mode in ("all", "backend", "api"):
        targets = sorted(p.name for p in (tests / "backend").glob("test_*.py"))
        if mode != "api":
            targets.append("modules")
        run(
            "pytest",
            back,
            py,
            "-m",
            "pytest",
            "-p",
            "regression_plugin",
            "-q",
            "--continue-on-collection-errors",
            "--ignore-glob=*/vendor/*",
            "--junitxml=" + str(out / "backend.xml"),
            "--cov=.",
            "--cov-config=coverage.ini",
            "--cov-report=json:" + str(out / "python.json"),
            *targets,
        )
    if mode in ("all", "frontend"):
        node(
            "vitest",
            "vitest/vitest.mjs",
            "run",
            "src",
            "--configLoader",
            "native",
            "--coverage",
            "--coverage.reporter=json-summary",
            "--coverage.reportsDirectory=" + str(out / "coverage"),
            "--reporter=junit",
            "--outputFile=" + str(out / "frontend.xml"),
        )
    if mode in ("all", "e2e"):
        if "build" not in errors:
            env.update(
                JWT_SECRET=os.urandom(32).hex(),
                CREDENTIALS_KEY=Fernet.generate_key().decode(),
                OWNER_USERNAME="first",
                OWNER_EMAIL="owner@example.com",
                OWNER_PASSWORD="example password 938",
                COOKIE_SECURE="false",
                TRUSTED_ORIGINS="http://127.0.0.1:18764",
                TRADEX_LEDGER=str(base / "browser.db"),
                DATABASE_URL="sqlite:///" + (base / "browser.db.auth").as_posix(),
            )
            with (out / "server.log").open("w") as log:
                server = subprocess.Popen(
                    [
                        py,
                        "-c",
                        "import regression_plugin; regression_plugin.serve()",
                    ],
                    cwd=back,
                    env=env,
                    stdout=log,
                    stderr=-2,
                )
                try:
                    for _ in range(120):
                        if server.poll() != None or "Uvicorn running" in (
                            out / "server.log"
                        ).read_text(errors="replace"):
                            break
                        time.sleep(0.25)
                    if server.poll() != None or "Uvicorn running" not in (
                        out / "server.log"
                    ).read_text(errors="replace"):
                        errors.append("server")
                    else:
                        node("browser", "@playwright/test/cli.js", "test")
                finally:
                    if server.poll() == None:
                        server.terminate()
                    server.wait()
    if mode in ("all", "quality"):
        run(
            "ruff",
            back,
            py,
            "-m",
            "ruff",
            "check",
            "--exclude",
            "vendor",
            "--select",
            "F",
            ".",
        )
        run(
            "vulture",
            back,
            py,
            "-m",
            "vulture",
            ".",
            "--exclude",
            "vendor",
            "--min-confidence",
            "90",
        )
        node("eslint", "eslint/bin/eslint.js", "src")
        node("knip", "knip/bin/knip.js")

from summary import write

write(out, mode, errors, time.time() - start)
sys.exit(bool(errors))
