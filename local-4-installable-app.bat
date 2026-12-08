@echo off
REM NaijaPrice - OPTIONAL: test the installable app + offline mode
REM Builds the real production version and serves it on http://localhost:4173
REM (the offline feature only works in this production version, not in step 3).
REM Needs local-2-backend.bat running. Stop step 3 first if it's running.
setlocal
cd /d "%~dp0NP Frontend-V2"
echo Building the production version...
call npm run build || (echo Build failed - see errors above. & pause & exit /b 1)
echo.
echo  Serving at http://localhost:4173 - leave this window OPEN, Ctrl+C to stop.
echo.
call npm run preview -- --open
pause
