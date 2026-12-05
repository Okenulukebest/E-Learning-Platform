@echo off
title LASU Learn - E-Learning Platform
color 0A
echo ========================================
echo   LASU Learn - Starting...
echo ========================================
echo.

:: 1. Go to script folder (works even if moved)
cd /d "%~dp0"

:: 2. Check Python
python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python not found!
    echo Please install Python from https://python.org - tick "Add to PATH"
    pause
    exit /b 1
)
echo [OK] Python found
python --version

:: 3. Create venv if not exists - SKIP if exists
if not exist "venv" (
    echo [SETUP] Creating virtual environment...
    python -m venv venv
) else (
    echo [SKIP] venv already exists
)

:: 4. Activate venv
call venv\Scripts\activate.bat

:: 5. Install requirements if not installed - SKIP check
if not exist "requirements.txt" (
    echo flask>requirements.txt
    echo werkzeug>>requirements.txt
    echo python-docx>>requirements.txt
)
echo [SETUP] Installing packages (skips already installed)...
pip install -r requirements.txt --quiet --disable-pip-version-check

:: 6. Create folders if not exist
if not exist "static\uploads" mkdir "static\uploads"
if not exist "templates" mkdir "templates"
if not exist "static" mkdir "static"

:: 7. Create .env / ADMIN PIN if not exists - SKIP if exists
if not exist ".env" (
    echo ADMIN_PIN=1234>.env
    echo [SETUP] Created .env with ADMIN_PIN=1234
) else (
    echo [SKIP] .env already exists
)

:: 8. Seed DB ONLY if lasu.db does NOT exist - SKIP if exists
if not exist "lasu.db" (
    echo [SETUP] First run - creating database...
    if exist "seed_courses.py" (
        python seed_courses.py
    ) else (
        echo [WARN] seed_courses.py not found, app.py will create empty DB
    )
) else (
    echo [SKIP] lasu.db already exists - keeping your users + courses
)

echo.
echo ========================================
echo   ADMIN PIN: Check console below
echo   URL: http://127.0.0.1:5000
echo   Press CTRL+C to stop
echo ========================================
echo.

:: 9. Run app - Load ADMIN_PIN from .env if set
for /f "tokens=1,2 delims==" %%a in (.env) do set %%a=%%b
echo ADMIN PIN is: %ADMIN_PIN%
python app.py

pause