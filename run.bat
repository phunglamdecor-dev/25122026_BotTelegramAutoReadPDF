@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion

REM Fix working directory to repo root (absolute, not dependent on CWD when autostarted)
pushd "%~dp0"

set "PROJECT_DIR=%~dp0"
set "UI_APP="
set "PYTHON_EXE="
set "PYTHON_EXE_W="

REM Auto-detect entry file in ui\ (desktop_app.py preferred, then app.py)
if exist "%PROJECT_DIR%ui\desktop_app.py" (
    set "UI_APP=%PROJECT_DIR%ui\desktop_app.py"
) else if exist "%PROJECT_DIR%ui\app.py" (
    set "UI_APP=%PROJECT_DIR%ui\app.py"
)

REM Find Python in repo venv (.venv or venv), prefer pythonw.exe to avoid black CMD window
if exist "%PROJECT_DIR%.venv\Scripts\pythonw.exe" (
    set "PYTHON_EXE_W=%PROJECT_DIR%.venv\Scripts\pythonw.exe"
    set "PYTHON_EXE=%PROJECT_DIR%.venv\Scripts\python.exe"
) else if exist "%PROJECT_DIR%.venv\Scripts\python.exe" (
    set "PYTHON_EXE=%PROJECT_DIR%.venv\Scripts\python.exe"
) else if exist "%PROJECT_DIR%venv\Scripts\pythonw.exe" (
    set "PYTHON_EXE_W=%PROJECT_DIR%venv\Scripts\pythonw.exe"
    set "PYTHON_EXE=%PROJECT_DIR%venv\Scripts\python.exe"
) else if exist "%PROJECT_DIR%venv\Scripts\python.exe" (
    set "PYTHON_EXE=%PROJECT_DIR%venv\Scripts\python.exe"
) else (
    set "PYTHON_EXE_W=pythonw.exe"
    set "PYTHON_EXE=python.exe"
)

echo =========================================
echo   BOT TELEGRAM AUTO READ PDF - DESKTOP GUI
echo =========================================
echo.

REM Check entry file exists; if not, list ui\ contents
if "%UI_APP%"=="" (
    echo [ERROR] No entry file found in ui\ (expected desktop_app.py or app.py)
    echo   Contents of ui\:
    if exist "%PROJECT_DIR%ui\" (
        dir /b "%PROJECT_DIR%ui\"
    ) else (
        echo     (ui\ directory does not exist)
    )
    echo.
    pause
    exit /b 1
)

echo [OK] Python: %PYTHON_EXE%
echo [OK] UI app: %UI_APP%
echo.

REM Check Python runs
"%PYTHON_EXE%" -c "import sys; print(sys.version)" >nul 2>&1
if %errorlevel% neq 0 (
    echo [ERROR] Cannot run Python: %PYTHON_EXE%
    echo   Please install Python or check the venv.
    echo.
    pause
    exit /b 1
)

echo   Starting Windows GUI...
echo   (Press Ctrl+C to stop if running in console mode)
echo =========================================

REM Prefer pythonw (no CMD window); fall back to python
if exist "%PYTHON_EXE_W%" (
    call "%PYTHON_EXE_W%" "%UI_APP%" %*
) else (
    call "%PYTHON_EXE%" "%UI_APP%" %*
)

if %errorlevel% neq 0 (
    echo.
    echo [ERROR] Failed to start GUI. See error above.
    echo.
    pause
    exit /b %errorlevel%
)

popd
endlocal
