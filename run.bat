@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion

REM Keep repo root as working directory (absolute, independent of CWD when autostarted)
pushd "%~dp0"

set "PROJECT_DIR=%~dp0"
set "PY_EXE="

REM Detect Python: .venv -> venv -> system python (prefer python.exe to catch import errors)
if exist "%PROJECT_DIR%.venv\Scripts\python.exe" (
    set "PY_EXE=%PROJECT_DIR%.venv\Scripts\python.exe"
) else if exist "%PROJECT_DIR%venv\Scripts\python.exe" (
    set "PY_EXE=%PROJECT_DIR%venv\Scripts\python.exe"
) else (
    set "PY_EXE=python.exe"
)

echo =========================================
echo   BOT TELEGRAM AUTO READ PDF - DESKTOP GUI
echo =========================================
echo   Project dir: %PROJECT_DIR%
echo   Python exe:  %PY_EXE%
echo.

REM Warn if config.json missing (non-fatal; UI can still preview PDFs)
if not exist "%PROJECT_DIR%config.json" (
    echo [CANH BAO] Khong tim thay config.json tai goc repo.
    echo   Vui long sao chep config.example.json thanh config.json va nhap telegram_bot_token.
    echo   UI con chay duoc o che do preview PDF (khong gui thuc Telegram).
    echo.
)

echo   Khoi dong ui.desktop_app...
echo =========================================

REM Launch UI as module; pass all command-line args (e.g. --minimized for autostart)
"%PY_EXE%" -m ui.desktop_app %*
set "EXIT_CODE=%errorlevel%"

popd
if %EXIT_CODE% neq 0 (
    echo.
    echo [ERROR] ui.desktop_app thoat voi ma loi %EXIT_CODE%.
    echo   Kiem tra cai dat PySide6 va cac thu vien trong requirements.txt.
    pause
) else (
    echo.
    echo [INFO] ui.desktop_app da dong cua so.
    pause
)
exit /b %EXIT_CODE%
