# Windows development

Use Python 3.11 and Node 24 as in regression CI. In PowerShell from root run

~~~powershell
python -m venv backend/.venv
backend/.venv/Scripts/python.exe -m pip install -r tests/backend/requirements-test.txt
backend/.venv/Scripts/python.exe -m pip install PyYAML==6.0.2
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
~~~

Use isolated paper settings per [deployment](deployment.md). Keep real credentials out. Run .venv/Scripts/python.exe -m config.run from backend and npm.cmd run dev from frontend in separate terminals. For framework development no app server is needed. See [testing](TESTING.md).
