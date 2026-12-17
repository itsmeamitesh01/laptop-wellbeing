Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")

baseDir = fso.GetParentFolderName(WScript.ScriptFullName)
shell.CurrentDirectory = baseDir

pyCmd = "C:\Dev\Python\pythonw.exe"

shell.Run pyCmd & " """ & baseDir & "\server.py""", 0, False
shell.Run pyCmd & " """ & baseDir & "\tracker.py""", 0, False
