@echo off
cd /d "%~dp0"
backend\.venv\Scripts\python.exe tests\regression.py %*
exit /b %errorlevel%
