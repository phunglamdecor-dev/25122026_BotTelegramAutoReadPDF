@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion

REM Luon fix thu muc lam viech ve goc repo (tuyet doi, khong phu thuoc CWD khi autostart)
cd /d "%~dp0"

set "PROJECT_DIR=%~dp0"
set "UI_APP=%PROJECT_DIR%ui\desktop_app.py"

REM Tim python trong venv cua repo (.venv hoac venv), uu tien pythonw de khong mo cua sổ CMD đen
set "PYTHON_EXE="
set "PYTHON_EXE_W="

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

REM Kiem tra ton tai ui\desktop_app.py
if not exist "%UI_APP%" (
    echo [LOI] Khong tim thay file giao dien: %UI_APP%
    echo   Vui long kiem tra lai thu muc ui\ cua repo.
    echo.
    pause
    exit /b 1
)

REM Kiem tra python co chay duoc khong
"%PYTHON_EXE%" -c "import sys; print(sys.version)" >nul 2>&1
if %errorlevel% neq 0 (
    echo [LOI] Khong chay duoc Python: %PYTHON_EXE%
    echo   Vui long cai dat Python hoac kiem tra lai mo truong ao.
    echo.
    pause
    exit /b 1
)

echo [OK] Python: %PYTHON_EXE%
echo [OK] Giao dien: %UI_APP%
echo.

REM Chuyen tiep tat ca tham so dong lenh (%*) den ui\desktop_app.py
REM Mac dinh chay giao dien Windows. Neu can chay an o tray: run.bat --minimized
echo   Dang khoi dong giao dien Windows...
echo   (Nhan Ctrl+C de tat neu chay o che do console)
echo =========================================

REM Uu tien pythonw (khong cua so CMD) neu co; neu khong co thi dung python
if exist "%PYTHON_EXE_W%" (
    call "%PYTHON_EXE_W%" "%UI_APP%" %*
) else (
    call "%PYTHON_EXE%" "%UI_APP%" %*
)

if %errorlevel% neq 0 (
    echo.
    echo [LOI] Khoi chay giao dien that lua. Xem loi tren de sua loi.
    echo.
    pause
    exit /b %errorlevel%
)

:endlocal
