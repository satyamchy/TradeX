# Offline checks

Use PowerShell at repository root after [setup](DEVELOPMENT.md). All example outputs describe synthetic tasks.

~~~powershell
$py = 'backend/.venv/Scripts/python.exe'
& $py -m unittest discover -s agent-framework/tests
& $py agent-framework/validate.py
& $py -B agent-framework/application-readiness/audit.py
& $py agent-framework/github_ops.py issue agent-framework/examples/bug.json --fixture agent-framework/examples/issues.json --dry-run
& $py agent-framework/contract_runner.py agent-framework/examples/task.json
& $py agent-framework/report.py agent-framework/examples/task.json
backend/.venv/Scripts/ruff.exe check --isolated agent-framework
~~~

The preview should flag synthetic #42. Run actionlint on .github/workflows/*.yml for Actions syntax. Local validation checks the TradeX form structure and label vocabulary. Verify actual rendering after rollout.

~~~powershell
& $py tests/regression.py backend
.\run-tests.cmd frontend
npm.cmd --prefix frontend run build
& $py -m pip check
~~~

Backend includes architecture checks. For complete regression install Chromium via npx playwright install chromium in frontend then run .\run-tests.cmd from root. Record observed exits and paths to sanitized evidence. Never use real provider accounts or live orders.
