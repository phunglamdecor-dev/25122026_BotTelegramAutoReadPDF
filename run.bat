@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion

REM Keep repo root as working directory (absolute, independent of CWD when autostarted)
pushd "%~dp0"

set "PROJECT_DIR=%~dp0"
set "PY_EXE="

REM Detect Python: .venv -> venv -> system python
if exist "%PROJECT_DIR%.venv\Scripts\python.exe" (
    set "PY_EXE=%PROJECT_DIR%.venv\Scripts\python.exe"
) else if exist "%PROJECT_DIR%venv\Scripts\python.exe" (
    set "PY_EXE=%PROJECT_DIR%venv\Scripts\python.exe"
) else (
    set "PY_EXE=python.exe"
)

REM Launch UI as module; pass all command-line args (e.g. --minimized for autostart)
"%PY_EXE%" -m ui.desktop_app %*
set "EXIT_CODE=%errorlevel%"

popd
if %EXIT_CODE% neq 0 (
    echo.
    echo [ERROR] ui.desktop_app exited with code %EXIT_CODE%.
    pause
)
exit /b %EXIT_CODE%
