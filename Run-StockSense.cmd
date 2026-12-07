@echo off
setlocal
cd /d "%~dp0Backend-API" || exit /b 1
if not exist ".cache" mkdir ".cache"
if /i "%~1"=="mysql" (
    set "LOCAL_SQLITE_PATH="
) else (
    set "LOCAL_SQLITE_PATH=%CD%\.cache\local-demo.sqlite3"
)
if not defined HF_HOME set "HF_HOME=%CD%\.cache\huggingface"
set "USE_TF=0"
set "PYTHONIOENCODING=utf-8"
set "SCHEDULER_ENABLED=false"
set "RUN_PY=python"
if exist ".runtime\Scripts\python.exe" set "RUN_PY=%CD%\.runtime\Scripts\python.exe"
if defined STOCKSENSE_PYTHON set "RUN_PY=%STOCKSENSE_PYTHON%"
if not defined STOCKSENSE_PYTHON if exist ".cache\verification\Scripts\python.exe" (
    "%RUN_PY%" -c "import fastapi, sqlalchemy, uvicorn" >nul 2>&1
    if errorlevel 1 set "RUN_PY=%CD%\.cache\verification\Scripts\python.exe"
)
"%RUN_PY%" -c "from app.db.init_db import init_db; from scripts.seed_stocks import seed; init_db(); seed()"
if errorlevel 1 goto failed
set "STOCKSENSE_API_ORIGIN=http://127.0.0.1:8081"
start "" /b "%RUN_PY%" -m uvicorn app.main:app --host 127.0.0.1 --port 8081
cd /d "%~dp0Frontend" || goto failed
powershell -NoProfile -Command "for ($i=0; $i -lt 30; $i++) { $body = curl.exe --noproxy * -fsS --max-time 2 http://127.0.0.1:8081/api/health 2>$null; if ($LASTEXITCODE -eq 0 -and ($body | ConvertFrom-Json).db -eq 'connected') { exit 0 }; Start-Sleep 1 }; exit 1"
if errorlevel 1 goto failed
node node_modules\vite\bin\vite.js --host 127.0.0.1 --port 5180 --strictPort --open
if errorlevel 1 goto failed
exit /b 0
:failed
echo StockSense could not start. Check the error above.
pause
exit /b 1
