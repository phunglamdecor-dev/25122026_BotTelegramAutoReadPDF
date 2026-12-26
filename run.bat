@echo off
chcp 65001 >nul
setlocal

pushd "%~dp0"

set "PROJECT_DIR=%~dp0"
set "PY_EXE=python.exe"

if exist "%PROJECT_DIR%.venv\Scripts\python.exe" set "PY_EXE=%PROJECT_DIR%.venv\Scripts\python.exe"
if exist "%PROJECT_DIR%venv\Scripts\python.exe" set "PY_EXE=%PROJECT_DIR%venv\Scripts\python.exe"

if not exist "%PROJECT_DIR%config.json" goto :noconfig
goto :header

:noconfig
echo [CANH BAO] Khong tim thay config.json tai goc repo.
echo   Vui long sao chep config.example.json thanh config.json va nhap telegram_bot_token.
echo   UI con chay duoc o che do preview PDF (khong gui thuc Telegram).
echo.

:header
echo =========================================
echo   BOT TELEGRAM AUTO READ PDF - DESKTOP GUI
echo =========================================
echo   Project dir: %PROJECT_DIR%
echo   Python exe:  %PY_EXE%
echo.
echo   Khoi dong ui.desktop_app...
echo =========================================

goto :runapp

:runapp
"%PY_EXE%" -m ui.desktop_app %*
set "EXIT_CODE=%errorlevel%"

popd
if "%EXIT_CODE%"=="0" goto :success
echo.
echo [ERROR] ui.desktop_app thoat voi ma loi %EXIT_CODE%.
echo   Kiem tra cai dat PySide6 va cac thu vien trong requirements.txt.
pause
exit /b %EXIT_CODE%

:success
echo.
echo [INFO] ui.desktop_app da dong cua so.
pause
exit /b 0
