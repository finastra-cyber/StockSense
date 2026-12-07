@echo off
setlocal
cd /d "%~dp0Backend-API" || exit /b 1
if exist ".runtime\Scripts\python.exe" goto dependencies
python -c "import sys; sys.exit(0 if sys.version_info[:2] in ((3,12),(3,13)) else 1)"
if errorlevel 1 (
    py -3.12 -m venv .runtime
) else (
    python -m venv .runtime
)
if errorlevel 1 goto failed
:dependencies
".runtime\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto failed
".runtime\Scripts\python.exe" scripts\prepare_finbert.py
if errorlevel 1 goto failed
cd /d "%~dp0Frontend" || goto failed
call npm.cmd ci
if errorlevel 1 goto failed
echo Setup complete. Run Run-StockSense.cmd from the project folder.
exit /b 0
:failed
echo Setup failed. Check the error above. Python 3.12 or 3.13, Node.js and internet access are required.
pause
exit /b 1
