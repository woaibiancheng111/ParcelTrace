@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
 py -3 -m venv .venv || exit /b 1
)
.venv\Scripts\python.exe -c "import fastapi,uvicorn,pydantic; assert (fastapi.__version__,uvicorn.__version__,pydantic.__version__)==('0.129.2','0.41.0','2.12.5')" >nul 2>&1
if errorlevel 1 (
 .venv\Scripts\python.exe -m pip install -r requirements.txt || exit /b 1
)
.venv\Scripts\python.exe lab.py %*
