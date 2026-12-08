@echo off
REM NaijaPrice - STEP 3: start the website on http://localhost:5173
REM Needs local-2-backend.bat running in another window.
setlocal
cd /d "%~dp0NP Frontend-V2"
if not exist "node_modules" (
  echo Installing website packages ^(first time only^)...
  call npm install || (echo npm install failed - is Node.js installed? & pause & exit /b 1)
)
echo.
echo  Website starting... it will open at http://localhost:5173
echo  Leave this window OPEN. Press Ctrl+C to stop.
echo.
call npm run dev -- --open
pause
