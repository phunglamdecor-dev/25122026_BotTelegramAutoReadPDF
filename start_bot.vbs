' start_bot.vbs - Hidden launcher for Bot Telegram Auto Read PDF GUI
' Called by: wscript.exe "D:\...\start_bot.vbs"
' Launches pythonw.exe -m ui.desktop_app --minimized with no console window.

Dim shell, fso, appRoot, pythonw, cmd

appRoot = "D:\3.VibeCode\25122026_BotTelegramAutoReadPDF"
Set shell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")

shell.CurrentDirectory = appRoot

' Prefer venv pythonw.exe, fall back to pythonw.exe on PATH
pythonw = appRoot & "\.venv\Scripts\pythonw.exe"
If Not fso.FileExists(pythonw) Then
    pythonw = "pythonw.exe"
End If

cmd = """" & pythonw & """ -m ui.desktop_app --minimized"
shell.Run cmd, 0, False
