Set WshShell = CreateObject("WScript.Shell")
WshShell.CurrentDirectory = CreateObject("Scripting.FileSystemObject").GetParentFolderName(WScript.ScriptFullName)
WshShell.Run "cmd /c START COURSES.bat", 0
WScript.Sleep 3500
WshShell.Run "http://127.0.0.1:5000"