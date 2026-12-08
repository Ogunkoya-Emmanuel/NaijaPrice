@echo off
REM NaijaPrice - STEP 2: start the backend API on http://localhost:8000
REM Leave this window open while testing. Press Ctrl+C to stop.
setlocal
cd /d "%~dp0NP Backend-V2"
if not exist ".env.local" (
  echo STOP: "NP Backend-V2\.env.local" not found - see LOCAL_TESTING.md step 1.
  pause
  exit /b 1
)
call venv\Scripts\activate.bat || (echo Run local-1-setup.bat first. & pause & exit /b 1)
echo.
echo  Backend starting... API docs: http://localhost:8000/docs
echo  Leave this window OPEN. Press Ctrl+C to stop.
echo.
uvicorn app.main:app --reload --port 8000
pause
