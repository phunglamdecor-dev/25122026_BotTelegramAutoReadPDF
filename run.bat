@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion

set "PROJECT_DIR=%~dp0"
set "VENV_PY=%PROJECT_DIR%.venv\Scripts\python.exe"
set "REQUIREMENTS=%PROJECT_DIR%requirements.txt"
set "CONFIG_FILE=%PROJECT_DIR%config.json"
set "CONFIG_EXAMPLE=%PROJECT_DIR%config.example.json"
set "ENV_FILE=%PROJECT_DIR%.env"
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

echo [3/4] Kiem tra tap tin cau hinh config.json...
if not exist "%CONFIG_FILE%" (
    echo   Chua co config.json, dang tao tu config.example.json...
    if exist "%CONFIG_EXAMPLE%" (
        copy "%CONFIG_EXAMPLE%" "%CONFIG_FILE%" >nul
    )
    echo [CANH BAO] File config.json da duoc tao. Vui long sua de nhap telegram_bot_token.
) else (
    echo   Da co config.json.
)

REM Canh bao neu con file .env cu
if exist "%ENV_FILE%" (
    echo [CANH BAO] Con ton tai file .env cu - bo qua, bot doc cau hinh tu config.json.
)

echo [4/4] Kiem tra telegram_bot_token trong config.json...
call "%VENV_PY%" -c "import json,sys; d=json.load(open(r'%CONFIG_FILE%',encoding='utf-8-sig')); t=d.get('telegram_bot_token',''); sys.exit(0 if t and t!='123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11' else 1)"
if %errorlevel% neq 0 (
    echo.
    echo [LOI] telegram_bot_token chua duoc cau hinh trong config.json
    echo   Vui long sua tep config.json va nhap token thuc tu @BotFather.
    echo.
    pause
    exit /b 1
)
echo   Token da kiem tra ok.

REM Kiem tra SUMMARY_LLM_API_KEY (canh bao chi, khong dung dung)
call "%VENV_PY%" -c "import json; d=json.load(open(r'%CONFIG_FILE%',encoding='utf-8-sig')); k=d.get('summary_llm_api_key',''); print('[CANH BAO] summary_llm_api_key trong - bot chay che do tom tat trich xuat (pypdf) de test.' if not k else '')"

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
