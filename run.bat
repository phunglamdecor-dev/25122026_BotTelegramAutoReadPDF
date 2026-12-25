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

REM Kiem tra python
where python >nul 2>&1
if %errorlevel% neq 0 (
    echo [LOI] Khong tim thay Python tren he thong. Vui long cai dat Python truoc.
    echo.
    pause
    exit /b 1
)

echo [1/4] Kiem tra mo truong ao (.venv)...
if not exist "%VENV_PY%" (
    echo   Chua co venv, dang tao...
    python -m venv "%PROJECT_DIR%.venv"
    if %errorlevel% neq 0 (
        echo [LOI] Tao venv that bai.
        echo.
        pause
        exit /b 1
    )
    echo   Da tao venv xong.
) else (
    echo   Da co venv.
)

echo [2/4] Cai dat thu vien tu requirements.txt...
call "%VENV_PY%" -m pip install -r "%REQUIREMENTS%"
if %errorlevel% neq 0 (
    echo [LOI] Cai dat thu vien that bai.
    echo.
    pause
    exit /b 1
)
echo   Da cai dat xong thu vien.

echo [3/4] Kiem tra tap tin cau hinh .env...
if not exist "%ENV_FILE%" (
    echo   Chua co .env, dang sao chep tu .env.example...
    copy "%ENV_EXAMPLE%" "%ENV_FILE%" >nul
    echo.
    echo =========================================
    echo   [CAN VIEC] Tap tin .env da duoc tao tai:
    echo   %ENV_FILE%
    echo   Vui long MO tap tin .env va nhap:
    echo     - TELEGRAM_BOT_TOKEN (bat buoc)
    echo     - SUMMARY_LLM_API_KEY (tuy chon)
    echo   Sau do chay lai run.bat.
    echo =========================================
    echo.
    pause
    exit /b 0
) else (
    echo   Da co .env.
)

echo [4/4] Kiem tra bien bat buoc TELEGRAM_BOT_TOKEN...
call :check_env_token
if %errorlevel% neq 0 (
    echo.
    echo [LOI] TELEGRAM_BOT_TOKEN chua duoc cau hinh dung trong .env
    echo   Vui long mo .env va thay the token thuc tu @BotFather.
    echo.
    pause
    exit /b 1
)
echo   Token da kiem tra ok.

call :check_llm_key

echo.
echo   Lua chon chay:
echo     1) Chay bot (polling)
echo     2) Chay giao dien giam sat (web dashboard)
echo     3) Chay ca hai (bot + dashboard)
echo.
set /p CHON="Nhap lua chon (1-3): "

if "%CHON%"=="1" goto run_bot
if "%CHON%"=="2" goto run_dashboard
if "%CHON%"=="3" goto run_both

echo [LOI] Lua chon khong hop le.
echo.
pause
exit /b 1

:run_bot
echo.
echo   Dang chay bot o che do polling.
echo   Nhan Ctrl+C de dung bot.
echo =========================================
call "%VENV_PY%" "%MAIN%"
echo.
echo   Bot da dung.
pause
goto end

:run_dashboard
echo.
echo   Dang chay giao dien giam sat tai http://127.0.0.1:5000
echo   Nhan Ctrl+C de dung.
echo =========================================
call "%VENV_PY%" "%DASHBOARD%"
echo.
echo   Dashboard da dung.
pause
goto end

:run_both
echo.
echo   Dang chay bot va giao dien giam sat.
echo   Dashboard: http://127.0.0.1:5000
echo   Nhan Ctrl+C de dung.
echo =========================================
start "" "%VENV_PY%" "%DASHBOARD%"
timeout /t 3 >nul
call "%VENV_PY%" "%MAIN%"
echo.
echo   Bot da dung.
pause
goto end

:end
endlocal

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

:check_llm_key
for /f "usebackq tokens=1,* delims==" %%a in ("%ENV_FILE%") do (
    set "key=%%a"
    set "val=%%b"
    if "!key!"=="SUMMARY_LLM_API_KEY" (
        if "!val!"=="" (
            echo [CANH BAO] SUMMARY_LLM_API_KEY trong - bot se chay che do tom tat trích xuất (pypdf) de test.
        )
    )
)
exit /b 0
