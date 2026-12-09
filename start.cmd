@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
 py -3 -m venv .venv || exit /b 1
)
.venv\Scripts\python.exe -m pip install -q -r requirements.txt || exit /b 1
echo Open http://127.0.0.1:8766
.venv\Scripts\python.exe run.py
