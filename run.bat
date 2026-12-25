@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion

set "PROJECT_DIR=%~dp0"
set "VENV_DIR=%PROJECT_DIR%.venv"
set "REQUIREMENTS=%PROJECT_DIR%requirements.txt"
set "ENV_FILE=%PROJECT_DIR%.env"
set "ENV_EXAMPLE=%PROJECT_DIR%.env.example"
set "MAIN=%PROJECT_DIR%main.py"

echo ==========================================
echo   TELEGRAM PDF SUMMARY BOT - RUN.BAT
echo ==========================================
echo.

REM Kiem tra python
where python >nul 2>&1
if %errorlevel% neq 0 (
    echo [Loi] Khong tim thay Python tren he thong. Vui loi cai dat Python truoc.
    pause
    exit /b 1
)

echo [1/5] Kiem tra va tao mo truong ảo (.venv)...
if not exist "%VENV_DIR%\Scripts\activate.bat" (
    echo   Chua co venv, dang tao...
    python -m venv "%VENV_DIR%"
    if %errorlevel% neq 0 (
        echo [Loi] Tao venv that bai.
        pause
        exit /b 1
    )
) else (
    echo   Da co venv.
)

echo [2/5] Cai dat thu vien tu requirements.txt...
call "%VENV_DIR%\Scripts\activate.bat"
python -m pip install -r "%REQUIREMENTS%"
if %errorlevel% neq 0 (
    echo [Loi] Cai dat thu vien that bai.
    pause
    exit /b 1
)

echo [3/5] Kiem tra tap tin cau hinh .env...
if not exist "%ENV_FILE%" (
    echo   Chua co .env, dang sao chep tu .env.example...
    copy "%ENV_EXAMPLE%" "%ENV_FILE%" >nul
    echo.
    echo ==========================================
    echo   [CAN VIEC] Tap tin .env da duoc tao tai:
    echo   %ENV_FILE%
    echo   Vui loi MO tap tin .env va nhap:
    echo     - TELEGRAM_BOT_TOKEN (bat buoc)
    echo     - SUMMARY_LLM_API_KEY (tuychon, neu muon su dung LLM)
    echo   Sau do chay lai run.bat.
    echo ==========================================
    pause
    exit /b 0
) else (
    echo   Da co .env.
)

echo [4/5] Kiem tra bien bat buoc TELEGRAM_BOT_TOKEN...
call :check_env_token
if %errorlevel% neq 0 (
    echo.
    echo [Can viec] TELEGRAM_BOT_TOKEN chua duoc cau hinh dung trong .env
    pause
    exit /b 1
)

echo [5/5] Dang khoi dong bot...
echo.
echo   Bot chay o che do polling. Nhan Ctrl+C de dung.
echo ==========================================
python "%MAIN%"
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
