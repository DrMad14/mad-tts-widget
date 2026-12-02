@echo off
setlocal
cd /d "%~dp0"
set "APP_DIR=%~dp0"
if "%APP_DIR:~-1%"=="\" set "APP_DIR=%APP_DIR:~0,-1%"

if not exist "%APP_DIR%\MadTTSWidget.exe" (
    echo [ERROR] MadTTSWidget.exe not found in %APP_DIR%.
    pause
    exit /b 1
)

echo Wiring Antigravity Stop hook and adding Windows Start Menu shortcut...
powershell -NoProfile -Command ^
  "$hp = Join-Path $env:USERPROFILE '.gemini\config\hooks.json'; " ^
  "New-Item -ItemType Directory -Force -Path (Split-Path $hp) | Out-Null; " ^
  "$data = if (Test-Path $hp) { Get-Content $hp -Raw | ConvertFrom-Json } else { [pscustomobject]@{} }; " ^
  "$cmd = '\"%APP_DIR%\MadTTSWidget.exe\" --stop-hook'; " ^
  "$hookObj = [pscustomobject]@{ enabled = $true; Stop = @([pscustomobject]@{ type = 'command'; command = $cmd; timeout = 5 }) }; " ^
  "$data | Add-Member -NotePropertyName 'mad-tts-stop' -NotePropertyValue $hookObj -Force; " ^
  "$data | ConvertTo-Json -Depth 6 | Set-Content $hp -Encoding UTF8; " ^
  "$lnk = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\Mad TTS Widget.lnk'; " ^
  "$ws = New-Object -ComObject WScript.Shell; $s = $ws.CreateShortcut($lnk); " ^
  "$s.TargetPath = '%APP_DIR%\MadTTSWidget.exe'; $s.WorkingDirectory = '%APP_DIR%'; " ^
  "$s.Description = 'Mad TTS Widget'; $s.IconLocation = '%APP_DIR%\mad_tts.ico,0'; $s.Save(); " ^
  "Write-Host 'Done! Hook wired to:' $hp; Write-Host 'Start Menu shortcut created:' $lnk"

echo.
echo You can now launch MadTTSWidget.exe (or find "Mad TTS Widget" in Windows Search).
pause
