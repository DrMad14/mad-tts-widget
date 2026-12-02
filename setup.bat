@echo off
setlocal EnableDelayedExpansion
cd /d "%~dp0"
set "APP_DIR=%~dp0"
if "%APP_DIR:~-1%"=="\" set "APP_DIR=%APP_DIR:~0,-1%"

echo ============================================
echo   Mad TTS Widget - 1-Click Windows Setup
echo ============================================
echo.

where python >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python 3.10+ not found on PATH. Install Python from python.org and retry.
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    where uv >nul 2>&1
    if !errorlevel!==0 (
        echo Creating virtual environment with uv...
        uv venv .venv --python 3.11
    ) else (
        echo Creating virtual environment with python -m venv...
        python -m venv .venv
    )
)

echo Installing Python dependencies...
where uv >nul 2>&1
if %errorlevel%==0 (
    uv pip install --python ".venv\Scripts\python.exe" -r requirements.txt
) else (
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
)
if errorlevel 1 (
    echo [ERROR] Failed to install dependencies.
    pause
    exit /b 1
)

if not exist "config.json" (
    copy /y "config.example.json" "config.json" >nul
)

echo Generating mad_tts.ico...
".venv\Scripts\python.exe" -c "from pathlib import Path; from icons import export_ico; export_ico(Path('mad_tts.ico'))"

set "CSC=C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
if exist "%CSC%" (
    echo Compiling MadTTSWidget.exe...
    "%CSC%" /nologo /target:winexe /optimize+ /win32icon:"mad_tts.ico" /out:"MadTTSWidget.exe" "launcher.cs"
    echo Adding Start Menu shortcut for Windows Search...
    powershell -NoProfile -Command "$lnk=Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\Mad TTS Widget.lnk'; $ws=New-Object -ComObject WScript.Shell; $s=$ws.CreateShortcut($lnk); $s.TargetPath='%APP_DIR%\MadTTSWidget.exe'; $s.WorkingDirectory='%APP_DIR%'; $s.Description='Mad TTS Widget'; $s.IconLocation='%APP_DIR%\mad_tts.ico,0'; $s.Save()"
) else (
    echo [WARN] .NET csc.exe not found; use launch.vbs to start silently.
)

echo Wiring Antigravity Stop hook into %%USERPROFILE%%\.gemini\config\hooks.json...
".venv\Scripts\python.exe" -c "import json, os; from pathlib import Path; hp=Path.home()/'.gemini'/'config'/'hooks.json'; hp.parent.mkdir(parents=True, exist_ok=True); data=json.loads(hp.read_text(encoding='utf-8')) if hp.exists() else {}; hook_cmd='python \"'+os.path.join(os.getcwd(), 'stop_hook.py')+'\"'; data['mad-tts-stop']={'enabled': True, 'Stop': [{'type': 'command', 'command': hook_cmd, 'timeout': 5}]}; hp.write_text(json.dumps(data, indent=2), encoding='utf-8'); print('Hook wired:', hp)"

echo.
echo Setup complete! Double-click MadTTSWidget.exe (or launch.vbs) to start.
pause
