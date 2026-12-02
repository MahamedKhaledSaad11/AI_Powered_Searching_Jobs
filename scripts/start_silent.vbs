Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")

scriptDir = fso.GetParentFolderName(WScript.ScriptFullName)
projectRoot = fso.GetParentFolderName(scriptDir)
pythonwExe = projectRoot & "\.venv\Scripts\pythonw.exe"

If Not fso.FileExists(pythonwExe) Then
    MsgBox "البيئة الافتراضية غير موجودة في: " & pythonwExe, vbCritical, "رادار وظائف AI"
    WScript.Quit 1
End If

shell.CurrentDirectory = projectRoot
cmd = """" & pythonwExe & """ -m uvicorn backend.app:app --host 127.0.0.1 --port 8765"
shell.Run cmd, 0, False
