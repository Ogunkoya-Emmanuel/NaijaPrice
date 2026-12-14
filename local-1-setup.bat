@echo off
REM ============================================================
REM  NaijaPrice - STEP 1: one-time local setup
REM  Installs Python packages and loads data into your TEST database.
REM  Safe: refuses to run unless NP Backend-V2\.env.local exists
REM  (that file points at the test copy, not the live database).
REM ============================================================
setlocal
cd /d "%~dp0NP Backend-V2"

if not exist ".env.local" (
  echo.
  echo  STOP: "NP Backend-V2\.env.local" was not found.
  echo  Create it first ^(see LOCAL_TESTING.md, step 1^) so this does not
  echo  change your LIVE database.
  echo.
  pause
  exit /b 1
)

if not exist "venv\Scripts\activate.bat" (
  echo Creating Python virtual environment...
  python -m venv venv || (echo Python not found. Install Python 3.12 first. & pause & exit /b 1)
)
call venv\Scripts\activate.bat

echo.
echo Installing / updating Python packages...
python -m pip install --upgrade pip -q
pip install -r requirements.txt -r requirements-dev.txt -q || (echo Package install failed. & pause & exit /b 1)

echo.
echo Updating the TEST database (migrations + data + demo prices)...
echo Check the "Target database" line below - it should NOT be your live branch.
python -m seed.seeder || (echo Seeding failed - see the error above. & pause & exit /b 1)

echo.
echo  Setup finished. Next: double-click local-2-backend.bat
pause
