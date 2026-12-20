@echo off
setlocal
cd /d "%~dp0"
if not exist backend\.venv\Scripts\python.exe (
  python -m venv backend\.venv || exit /b 1
)
set PY=backend\.venv\Scripts\python.exe
%PY% -c "import jwt,psycopg,bcrypt,cryptography,fastapi,uvicorn,dhanhq,dotenv,tzdata,websockets,httpx,yfinance,curl_cffi,sqlalchemy,pydantic_settings" || (
  %PY% -m pip install -r backend\requirements-api.txt || exit /b 1
)
if not exist frontend\node_modules\.bin\vite.cmd (
  call npm.cmd --prefix frontend ci || exit /b 1
)
call npm.cmd --prefix frontend run build || exit /b 1
cd backend
.venv\Scripts\python.exe -m config.run
