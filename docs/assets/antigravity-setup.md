# Mad TTS Widget — Automated Setup Blueprint (Google Antigravity)

> **Instructions for Google Antigravity:** Follow these steps in order on the user's Windows 10/11 PC to download, install, connect, and verify **Mad TTS Widget** automatically.

## 1. Download & Extract the Portable Windows Build
1. Choose a permanent install folder, such as:
   - `%LOCALAPPDATA%\MadTTSWidget` (no admin rights needed), or
   - `C:\Apps\MadTTSWidget`
2. Download the latest portable Windows ZIP:
   - `https://github.com/DrMad14/mad-tts-widget/releases/latest/download/MadTTSWidget-Windows.zip`
3. Extract the archive into the chosen install folder so `MadTTSWidget.exe` and `mad_tts.ico` live directly inside `<INSTALL_DIR>` (if the ZIP unpacks a nested subfolder, move its contents up or set `<INSTALL_DIR>` to the folder containing `MadTTSWidget.exe`).

```powershell
$installDir = Join-Path $env:LOCALAPPDATA "MadTTSWidget"
$zipPath = Join-Path $env:TEMP "MadTTSWidget-Windows.zip"
New-Item -ItemType Directory -Force -Path $installDir | Out-Null
Invoke-WebRequest -Uri "https://github.com/DrMad14/mad-tts-widget/releases/latest/download/MadTTSWidget-Windows.zip" -OutFile $zipPath
Expand-Archive -Path $zipPath -DestinationPath $installDir -Force
Remove-Item $zipPath -Force
```

*(Confirm `MadTTSWidget.exe` exists in `$installDir`; if it is inside a nested directory, adjust `$installDir` accordingly.)*

## 2. Wire the Antigravity `Stop` Hook (Non-Destructive Merge)
Safely merge `mad-tts-stop` into `%USERPROFILE%\.gemini\config\hooks.json` without overwriting any existing hooks:

```powershell
$hooksPath = Join-Path $env:USERPROFILE ".gemini\config\hooks.json"
New-Item -ItemType Directory -Force -Path (Split-Path $hooksPath) | Out-Null

$data = if (Test-Path $hooksPath) {
    Get-Content $hooksPath -Raw | ConvertFrom-Json
} else {
    [pscustomobject]@{}
}

$exePath = Join-Path $installDir "MadTTSWidget.exe"
$hookObj = [pscustomobject]@{
    enabled = $true
    Stop = @(
        [pscustomobject]@{
            type    = "command"
            command = "`"$exePath`" --stop-hook"
            timeout = 5
        }
    )
}

$data | Add-Member -NotePropertyName "mad-tts-stop" -NotePropertyValue $hookObj -Force
$data | ConvertTo-Json -Depth 8 | Set-Content $hooksPath -Encoding UTF8
```

## 3. Add Windows Start Menu & Search Shortcut
```powershell
$shortcutPath = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs\Mad TTS Widget.lnk"
$ws = New-Object -ComObject WScript.Shell
$sc = $ws.CreateShortcut($shortcutPath)
$sc.TargetPath = Join-Path $installDir "MadTTSWidget.exe"
$sc.WorkingDirectory = $installDir
$sc.Description = "Mad TTS Widget"
$sc.IconLocation = "$(Join-Path $installDir 'mad_tts.ico'),0"
$sc.Save()
```

## 4. Launch & Verify
1. Launch `"$installDir\MadTTSWidget.exe"` detached (so it stays running in the background):
   ```powershell
   Start-Process -FilePath (Join-Path $installDir "MadTTSWidget.exe") -WorkingDirectory $installDir
   ```
2. Wait 2 seconds, then verify both the hook config and the widget's local HTTP server (`127.0.0.1:18765`, or `local_port` in `config.json`):
   - Confirm `%USERPROFILE%\.gemini\config\hooks.json` contains `"mad-tts-stop"`.
   - Test sending a verification payload to `http://127.0.0.1:18765/new-reply`:
     ```powershell
     Invoke-RestMethod -Uri "http://127.0.0.1:18765/new-reply" -Method Post -ContentType "application/json" -Body '{"text":"Mad TTS Widget is installed and connected to Antigravity.","force":true}'
     ```
3. Report to the user:
   - The install path (`$installDir`)
   - Confirmation that `hooks.json` (`mad-tts-stop`) and the Start Menu shortcut were created
   - Confirmation that `MadTTSWidget.exe` is running and responsive
   - Note that **Auto-Speak New Replies** can be toggled anytime from **Settings → Widget** or the widget's right-click menu.
