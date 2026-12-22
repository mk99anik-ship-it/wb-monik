@echo off
setlocal
cd /d "%~dp0"

echo ==================================================
echo   Wildberries Sales Monitor (Local API)
echo ==================================================

set "PY_CMD="
python --version >nul 2>&1
if not errorlevel 1 (
    set "PY_CMD=python"
) else (
    py -3 --version >nul 2>&1
    if not errorlevel 1 (
        set "PY_CMD=py -3"
    )
)

if "%PY_CMD%"=="" (
    echo [ERROR] Python 3.10+ not found in PATH.
    echo Install Python from https://www.python.org/downloads/ and check "Add Python to PATH".
    pause
    exit /b 1
)

echo [1/3] Checking Python packages...
%PY_CMD% -c "import fastapi, uvicorn, streamlit, plotly, pandas, requests" >nul 2>&1
if errorlevel 1 (
    echo Installing packages from requirements.txt...
    %PY_CMD% -m pip install -r requirements.txt
    if errorlevel 1 (
        echo [ERROR] Failed to install packages from requirements.txt.
        pause
        exit /b 1
    )
)

echo [2/3] Starting local WB API gateway on http://127.0.0.1:8000 ...
start "WB API Gateway" /min cmd /k "%PY_CMD% wb_api_gateway.py"

timeout /t 2 /nobreak >nul

echo [3/3] Starting dashboard on http://127.0.0.1:8501 ...
echo Close both windows to stop the monitor.
%PY_CMD% -m streamlit run dashboard.py --server.port 8501

if errorlevel 1 (
    echo [ERROR] Dashboard exited with an error.
    pause
)
endlocal
