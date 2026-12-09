@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
 py -3 -m venv .venv || exit /b 1
)
.venv\Scripts\python.exe -c "import fastapi,uvicorn,pydantic; assert (fastapi.__version__,uvicorn.__version__,pydantic.__version__)==('0.129.2','0.41.0','2.12.5')" >nul 2>&1
if errorlevel 1 (
 .venv\Scripts\python.exe -m pip install -q -r requirements.txt || exit /b 1
)
if /I "%~1"=="model" (
 set "PARCEL_MODEL_URL=http://127.0.0.1:11434/v1"
 set "PARCEL_MODEL_NAME=qwen2.5:0.5b"
 set "PARCEL_MODEL_TIMEOUT=30"
)
echo Open http://127.0.0.1:8766
.venv\Scripts\python.exe run.py
