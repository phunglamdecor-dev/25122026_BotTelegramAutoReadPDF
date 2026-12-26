@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion

REM Script phu: chay bot Telegram nen (polling) - duoc tach ra tu run.bat
REM de khong lam mat cach chay bot cu khi run.bat chuyen sang khoi dong GUI.
cd /d "%~dp0"

set "PROJECT_DIR=%~dp0"
set "MAIN=%PROJECT_DIR%main.py"
set "VENV_PY=%PROJECT_DIR%.venv\Scripts\python.exe"

echo =========================================
echo   BOT TELEGRAM - CHAY NEN (POLLING)
echo =========================================
echo.

REM Kiem tra python
if not exist "%VENV_PY%" (
    echo [LOI] Khong tim thay venv python: %VENV_PY%
    echo   Vui long chay run.bat de tao venv va cai dat thu vien truoc.
    echo.
    pause
    exit /b 1
)

echo   Dang chay bot o che do polling.
echo   Nhan Ctrl+C de dung bot.
echo =========================================
call "%VENV_PY%" "%MAIN%" %*

echo.
echo   Bot da dung.
pause
goto end

:end
endlocal
