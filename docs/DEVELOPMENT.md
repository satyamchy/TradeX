# Windows development

## Choose a workflow

| Request | Workflow | Finish |
|---|---|---|
| Fix a typo or a scoped layout bug | Direct | Edit approved files, run relevant tests and lint, inspect the diff and summarize results. |
| Run a suite or reproduce a failure | Direct testing | Run offline checks and report evidence. Leave code and tests untouched. |
| Implement a feature, change major architectural boundaries or run /agent-task or /fix-issue | Managed | Use the [issue and spec contract](../agent-framework/CONTRACT.md), architecture review, coordinated implementation, independent tests and review, then await merge approval. |

A small fix can reference an issue without starting managed work. Use a plain request for direct edits or /run-tests for standalone checks. If a fix grows into a feature or major redesign, pause and agree on the spec first. High-risk approval and trading safeguards apply throughout. The developer controls commits, pushes and merges. Existing CI and branch protections apply to both workflows.

## Setup

Use Python 3.11 and Node 24 as in regression CI. In PowerShell from root run

~~~powershell
python -m venv backend/.venv
backend/.venv/Scripts/python.exe -m pip install -r tests/backend/requirements-test.txt
backend/.venv/Scripts/python.exe -m pip install PyYAML==6.0.2
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
~~~

Use isolated paper settings per [deployment](deployment.md). Keep real credentials out. Run .venv/Scripts/python.exe -m config.run from backend and npm.cmd run dev from frontend in separate terminals. For framework development no app server is needed. See [testing](TESTING.md).
