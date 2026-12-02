@echo off
setlocal
set "EXE=%~dp0MadTTSWidget.exe"
reg query "HKCU\Software\Microsoft\Windows\CurrentVersion\Run" /v "Mad TTS Widget" >nul 2>&1
if %errorlevel%==0 (
    reg delete "HKCU\Software\Microsoft\Windows\CurrentVersion\Run" /v "Mad TTS Widget" /f >nul
    echo Removed Mad TTS Widget from Windows Startup.
) else (
    reg add "HKCU\Software\Microsoft\Windows\CurrentVersion\Run" /v "Mad TTS Widget" /t REG_SZ /d "\"%EXE%\"" /f >nul
    echo Added Mad TTS Widget to Windows Startup (visible in Task Manager Startup apps).
)
pause
