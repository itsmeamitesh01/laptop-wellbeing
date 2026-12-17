Option Explicit

Dim fso, shell, baseDir, venvPy, venvPyw, pyCmd, testCode
Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")

baseDir = fso.GetParentFolderName(WScript.ScriptFullName)
shell.CurrentDirectory = baseDir

venvPy  = baseDir & "\.venv\Scripts\python.exe"
venvPyw = baseDir & "\.venv\Scripts\pythonw.exe"
pyCmd   = ""

' Prefer local .venv only when required packages are installed in it
If fso.FileExists(venvPy) And fso.FileExists(venvPyw) Then
    On Error Resume Next
    testCode = shell.Run("""" & venvPy & """ -c ""import fastapi, uvicorn, psutil""", 0, True)
    If Err.Number = 0 And testCode = 0 Then
        pyCmd = """" & venvPyw & """"
    End If
    Err.Clear
    On Error GoTo 0
End If

' Fall back to pythonw on system PATH (global Python install)
If pyCmd = "" Then
    pyCmd = "pythonw"
End If

shell.Run pyCmd & " """ & baseDir & "\server.py""", 0, False
shell.Run pyCmd & " """ & baseDir & "\tracker.py""", 0, False
