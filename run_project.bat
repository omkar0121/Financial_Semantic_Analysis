@echo off
setlocal enabledelayedexpansion

echo ===================================================
echo   Financial Document Management - Setup and Test
echo ===================================================
echo.

:: 1. Check Python installation
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [ERROR] Python is not installed or not available in the system PATH.
    echo Please install Python 3.10+ and try again.
    pause
    exit /b 1
)

:: 2. Terminate any process using port 8000 before starting
echo [SETUP] Cleaning up port 8000...
for /f "tokens=5" %%a in ('netstat -aon ^| findstr :8000') do (
    echo Killing process on port 8000 with PID %%a...
    taskkill /F /PID %%a >nul 2>&1
)

:: 3. Clean up previous test storage
echo [SETUP] Cleaning previous database and storage artifacts...
if exist storage (
    rd /s /q storage
)

:: 4. Create Virtual Environment if it does not exist
if not exist .venv (
    echo [SETUP] Creating virtual environment (.venv)...
    python -m venv .venv
    if %errorlevel% neq 0 (
        echo [ERROR] Failed to create virtual environment.
        pause
        exit /b 1
    )
) else (
    echo [SETUP] Virtual environment (.venv) already exists.
)

:: 5. Install Dependencies
echo [SETUP] Installing and upgrading dependencies...
.venv\Scripts\python -m pip install --upgrade pip
.venv\Scripts\pip install -r requirements.txt
if %errorlevel% neq 0 (
    echo [ERROR] Failed to install dependencies.
    pause
    exit /b 1
)

:: 6. Start FastAPI Server in background
echo [SERVER] Starting FastAPI server on port 8000...
start "FastAPI Server" /Min .venv\Scripts\python -m uvicorn app.main:app --port 8000

:: 7. Wait for server to boot up
echo [SERVER] Waiting for server boot and HuggingFace weights validation (12 seconds)...
timeout /t 12 /nobreak >nul

:: 8. Run Verification Tests
echo [TEST] Running E2E automated integration tests...
.venv\Scripts\python verify_system.py
set TEST_STATUS=%errorlevel%

:: 9. Post-test cleanup (Stop uvicorn server)
echo.
echo [SERVER] Stopping background FastAPI server...
for /f "tokens=5" %%a in ('netstat -aon ^| findstr :8000') do (
    taskkill /F /PID %%a >nul 2>&1
)

if %TEST_STATUS% equ 0 (
    echo.
    echo ===================================================
    echo   [SUCCESS] All E2E Integration tests passed!
    echo ===================================================
) else (
    echo.
    echo ===================================================
    echo   [FAILED] E2E Integration tests failed.
    echo ===================================================
)

echo.
echo Press any key to exit...
pause >nul
