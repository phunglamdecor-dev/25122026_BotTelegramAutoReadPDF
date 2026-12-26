@echo off
chcp 65001 >nul
setlocal EnableDelayedExpansion

pushd "%~dp0"

set "PROJECT_DIR=%~dp0"
set "PY_EXE=python.exe"
set "KEEP_CMD=0"

:: Parse arguments: --keep-cmd keeps the CMD window open; other args passed to GUI
set "GUI_ARGS="
:parse_args
if "%~1"=="" goto :args_done
if /I "%~1"=="--keep-cmd" (
    set "KEEP_CMD=1"
    shift
    goto :parse_args
)
set "GUI_ARGS=!GUI_ARGS! %~1"
shift
goto :parse_args
:args_done

:: Detect Python executable (prefer venv)
if exist "%PROJECT_DIR%.venv\Scripts\python.exe" set "PY_EXE=%PROJECT_DIR%.venv\Scripts\python.exe"
if exist "%PROJECT_DIR%venv\Scripts\python.exe" set "PY_EXE=%PROJECT_DIR%venv\Scripts\python.exe"

:: Detect pythonw.exe (GUI, no console) if available
set "PYW_EXE="
if exist "%PROJECT_DIR%.venv\Scripts\pythonw.exe" set "PYW_EXE=%PROJECT_DIR%.venv\Scripts\pythonw.exe"
if exist "%PROJECT_DIR%venv\Scripts\pythonw.exe" set "PYW_EXE=%PROJECT_DIR%venv\Scripts\pythonw.exe"

if not exist "%PROJECT_DIR%config.json" goto :noconfig
goto :header

:noconfig
echo [CANH BAO] Khong tim thay config.json tai goc repo.
echo   Vui long sao chep config.example.json thanh config.json va nhap telegram_bot_token.
echo   UI con chay duoc o che do preview PDF (khong gui thuc Telegram).
echo.

:header
if "%KEEP_CMD%"=="1" (
    echo =========================================
    echo   BOT TELEGRAM AUTO READ PDF - DESKTOP GUI
    echo =========================================
    echo   Project dir: %PROJECT_DIR%
    echo   Python exe:  %PY_EXE%
    echo   GUI args:    !GUI_ARGS!
    echo.
    echo   Khoi dong ui.desktop_app (CMD duoc giu lai de debug)...
    echo =========================================
) else (
    echo Dang khoi dong Bot Telegram Auto Read PDF (GUI)…
)

goto :runapp

:runapp
:: Neu co pythonw.exe va khong yeu cau giu CMD -> chay pythonw de tat cua so CMD
if "%KEEP_CMD%"=="0" if defined PYW_EXE if exist "%PYW_EXE%" (
    start "" "%PYW_EXE%" -m ui.desktop_app !GUI_ARGS!
    goto :end
)

:: Fallback: chay python.exe an (detached) de CMD co the dong, GUI van chay nen
if "%KEEP_CMD%"=="0" (
    start /B /D "%PROJECT_DIR%" "%PY_EXE%" -m ui.desktop_app !GUI_ARGS!
    goto :end
)

:: Giu CMD (debug): chay truc tiep va cho pause cuoi
"%PY_EXE%" -m ui.desktop_app !GUI_ARGS!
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

:end
:: Tinh trang: CMD dong ngay (neu khong --keep-cmd), GUI + bot chay lien tuc nen
popd
exit /b 0
