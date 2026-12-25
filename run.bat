@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion

set "PROJECT_DIR=%~dp0"
set "VENV_PY=%PROJECT_DIR%.venv\Scripts\python.exe"
set "REQUIREMENTS=%PROJECT_DIR%requirements.txt"
set "ENV_FILE=%PROJECT_DIR%.env"
set "ENV_EXAMPLE=%PROJECT_DIR%.env.example"
set "MAIN=%PROJECT_DIR%main.py"
set "DASHBOARD=%PROJECT_DIR%bot\dashboard.py"

echo =========================================
echo   TELEGRAM PDF SUMMARY BOT
echo =========================================
echo.
echo   1) Chay bot (polling)
echo   2) Chay giao dien giam sat (web dashboard)
echo   3) Chay ca hai (bot + dashboard)
echo.
set /p CHON="Nhap lua chon (1-3): "
echo.

REM Check python exists
where python >nul 2>&1
if %errorlevel% neq 0 (
    echo [Loi] Khong tim thay Python tren he thong. Vui long cai dat Python truoc.
    pause
    exit /b 1
)

REM Tao venv neu chua co
if not exist "%VENV_PY%" (
    echo [1/3] Tao mo truong ao (.venv)...
    python -m venv "%PROJECT_DIR%.venv"
    if %errorlevel% neq 0 (
        echo [Loi] Tao venv that bai.
        pause
        exit /b 1
    )
) else (
    echo [OK] Da co venv.
)

REM Cai dat thu vien
echo [2/3] Cai dat thu vien tu requirements.txt...
call "%VENV_PY%" -m pip install -r "%REQUIREMENTS%"
if %errorlevel% neq 0 (
    echo [Loi] Cai dat thu vien that bai.
    pause
    exit /b 1
)

REM Kiem tra .env
echo [3/3] Kiem tra tap tin cau hinh .env...
if not exist "%ENV_FILE%" (
    echo   Chua co .env, dang sao chep tu .env.example...
    copy "%ENV_EXAMPLE%" "%ENV_FILE%" >nul
    echo.
    echo =========================================
    echo   [CAN VIEC] Tap tin .env da duoc tao tai:
    echo   %ENV_FILE%
    echo   Vui long MO tap tin .env va nhap:
    echo     - TELEGRAM_BOT_TOKEN (bat buoc)
    echo     - SUMMARY_LLM_API_KEY (tuy chon, neu muon su dung LLM)
    echo   Sau do chay lai run.bat.
    echo =========================================
    pause
    exit /b 0
) else (
    echo   Da co .env.
)

REM Kiem tra token
call :check_env_token
if %errorlevel% neq 0 (
    echo.
    echo [Can viec] TELEGRAM_BOT_TOKEN chua duoc cau hinh dung trong .env
    pause
    exit /b 1
)

REM Chay theo lua chon
if "%CHON%"=="1" goto run_bot
if "%CHON%"=="2" goto run_dashboard
if "%CHON%"=="3" goto run_both
echo [Loi] Lua chon khong hop le.
pause
exit /b 1

:run_bot
echo.
echo   Dang chay bot o che do polling. Nhan Ctrl+C de dung.
echo =========================================
call "%VENV_PY%" "%MAIN%"
goto end

:run_dashboard
echo.
echo   Dang chay giao dien giam sat tai http://127.0.0.1:5000
echo   Nhan Ctrl+C de dung.
echo =========================================
call "%VENV_PY%" "%DASHBOARD%"
goto end

:run_both
echo.
echo   Dang chay bot va giao dien giam sat.
echo   Truy cap dashboard tai: http://127.0.0.1:5000
echo   Nhan Ctrl+C de dung.
echo =========================================
start "" "%VENV_PY%" "%DASHBOARD%"
timeout /t 3 >nul
call "%VENV_PY%" "%MAIN%"
goto end

:end
endlocal
goto :eof

:check_env_token
for /f "usebackq tokens=1,* delims==" %%a in ("%ENV_FILE%") do (
    set "key=%%a"
    set "val=%%b"
    if "!key!"=="TELEGRAM_BOT_TOKEN" (
        if not "!val!"=="" if not "!val!"=="123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11" (
            exit /b 0
        )
    )
)
exit /b 1
