Set fso = CreateObject("Scripting.FileSystemObject")
Set WshShell = CreateObject("WScript.Shell")
appDir = fso.GetParentFolderName(WScript.ScriptFullName)
pyw = appDir & "\.venv\Scripts\pythonw.exe"
appScript = appDir & "\app.py"
WshShell.Run """" & pyw & """ """ & appScript & """", 0, False
