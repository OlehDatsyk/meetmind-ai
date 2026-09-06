@echo off
setlocal EnableDelayedExpansion
title MeetMind AI - Startup

echo ===========================================
echo MeetMind AI - Starting Up
echo AI-Powered Meeting Intelligence Assistant
echo Was made by Oleh Datsyk
echo ===========================================
echo.

cd /d "%~dp0"
echo Working directory: "%CD%"
echo.

REM --- 1. Check app.py exists ---
if not exist "app.py" (
    echo [ERROR] app.py was not found in this folder.
    echo Make sure this script sits in the MeetMind AI project root.
    echo.
    pause
    exit /b 1
)

REM --- 2. Check requirements.txt exists ---
if not exist "requirements.txt" (
    echo [ERROR] requirements.txt was not found in this folder.
    echo.
    pause
    exit /b 1
)

REM --- 3/4/5. Check Python is installed, recommend 3.11+ ---
where python >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python was not found on PATH.
    echo Please install Python 3.11 or newer from https://www.python.org/downloads/
    echo and make sure "Add python.exe to PATH" is checked during installation.
    echo.
    pause
    exit /b 1
)

for /f "tokens=2 delims= " %%v in ('python --version 2^>^&1') do set PY_VERSION=%%v
echo Detected Python version: %PY_VERSION%
for /f "tokens=1,2 delims=." %%a in ("%PY_VERSION%") do (
    set PY_MAJOR=%%a
    set PY_MINOR=%%b
)
if %PY_MAJOR% LSS 3 (
    echo [WARNING] Python 3.11+ is recommended. You have %PY_VERSION%.
) else (
    if %PY_MAJOR%==3 if %PY_MINOR% LSS 11 (
        echo [WARNING] Python 3.11+ is recommended for best compatibility. You have %PY_VERSION%.
    )
)
echo.

REM --- 6/7. Detect missing/broken/copied virtual environment ---
set VENV_OK=1
if not exist ".venv\Scripts\python.exe" set VENV_OK=0
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -c "import sys" >nul 2>nul
    if errorlevel 1 set VENV_OK=0
)

if "%VENV_OK%"=="0" (
    echo Virtual environment missing or broken - creating a fresh one...
    if exist ".venv" (
        rmdir /s /q ".venv" >nul 2>nul
    )
    python -m venv ".venv"
    if errorlevel 1 (
        echo [ERROR] Failed to create the virtual environment.
        echo.
        pause
        exit /b 1
    )
) else (
    echo Existing virtual environment looks OK.
)
echo.

REM --- 8. Activate venv ---
call ".venv\Scripts\activate.bat"
if errorlevel 1 (
    echo [ERROR] Failed to activate the virtual environment.
    echo.
    pause
    exit /b 1
)

REM --- 9. Upgrade pip ---
echo Upgrading pip...
python -m pip install --upgrade pip >nul

REM --- 10. Install requirements.txt ---
echo Installing dependencies from requirements.txt (this can take a minute the first time)...
python -m pip install -r requirements.txt
if errorlevel 1 (
    echo [ERROR] Dependency installation failed. See the output above for details.
    echo.
    pause
    exit /b 1
)
echo.

REM --- 11/12. Check .env, copy from .env.example if missing ---
if not exist ".env" (
    if exist ".env.example" (
        copy ".env.example" ".env" >nul
        echo Created .env from .env.example.
    ) else (
        echo [WARNING] No .env or .env.example file found. The app will run with no AI providers configured.
    )
) else (
    echo Found existing .env file.
)
echo.

REM --- 13. Tell the user to configure API keys ---
echo ---------------------------------------------------------
echo IMPORTANT: Open ".env" in a text editor and set at least:
echo   OPENAI_API_KEY=...        (required for transcription, and for OpenAI analysis)
echo   ANTHROPIC_API_KEY=...     (optional - enables Claude analysis + fallback)
echo   GEMINI_API_KEY=...        (optional - enables Gemini analysis + fallback)
echo MeetMind AI will still start without any keys, but transcription and
echo AI analysis features will be unavailable until at least OPENAI_API_KEY is set.
echo ---------------------------------------------------------
echo.

REM --- 14. Start Uvicorn in a separate window, keep logs visible ---
echo Starting MeetMind AI server in a new window...
start "MeetMind AI - Server" cmd /k ""%CD%\.venv\Scripts\python.exe" -m uvicorn app:app --host 127.0.0.1 --port 8000 --reload"

REM --- 15. Wait for health endpoint (up to ~30 seconds) ---
echo Waiting for the server to become ready...
set READY=0
for /l %%i in (1,1,30) do (
    if "!READY!"=="0" (
        curl -s -o nul -w "%%{http_code}" http://localhost:8000/api/health > "%TEMP%\meetmind_health.txt" 2>nul
        set /p HEALTH_CODE=<"%TEMP%\meetmind_health.txt"
        if "!HEALTH_CODE!"=="200" (
            set READY=1
        ) else (
            timeout /t 1 /nobreak >nul
        )
    )
)

if "%READY%"=="0" (
    echo [WARNING] The server did not respond within 30 seconds.
    echo Check the "MeetMind AI - Server" window for errors.
    echo.
    pause
    exit /b 1
)

echo Server is up.
echo.

REM --- 16/17/18. Open browser, prefer Chrome ---
set CHROME_PATH=
if exist "%ProgramFiles%\Google\Chrome\Application\chrome.exe" set "CHROME_PATH=%ProgramFiles%\Google\Chrome\Application\chrome.exe"
if exist "%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe" set "CHROME_PATH=%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"
if exist "%LocalAppData%\Google\Chrome\Application\chrome.exe" set "CHROME_PATH=%LocalAppData%\Google\Chrome\Application\chrome.exe"

if defined CHROME_PATH (
    echo Opening MeetMind AI in Google Chrome...
    start "" "%CHROME_PATH%" "http://localhost:8000"
) else (
    echo Opening MeetMind AI in your default browser...
    start "" "http://localhost:8000"
)

echo.
echo ===========================================================
echo MeetMind AI is running at http://localhost:8000
echo Server logs are visible in the "MeetMind AI - Server" window.
echo Close that window (or press Ctrl+C inside it) to stop the app.
echo ===========================================================
echo.
pause
exit /b 0
