@echo off
cd /d "%~dp0"
".venv\Scripts\python.exe" "app.py"
if errorlevel 1 (
    echo.
    echo App exited with an error. Check app.log for details.
)
pause
