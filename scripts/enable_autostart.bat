@echo off
chcp 65001 >nul
set "SCRIPT_DIR=%~dp0"
set "TARGET=%SCRIPT_DIR%start_silent.vbs"
set "STARTUP=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup"
set "SHORTCUT=%STARTUP%\AI_Job_Radar.lnk"

powershell -NoProfile -Command "$ws = New-Object -ComObject WScript.Shell; $s = $ws.CreateShortcut('%SHORTCUT%'); $s.TargetPath = 'wscript.exe'; $s.Arguments = '\"%TARGET%\"'; $s.WorkingDirectory = '%SCRIPT_DIR%..'; $s.Description = 'AI Freelance Job Radar Background Server'; $s.Save()"

if exist "%SHORTCUT%" (
    echo [OK] تم تفعيل التشغيل التلقائي لرادار الوظائف مع إقلاع الويندوز بنجاح!
    echo المسار: %SHORTCUT%
) else (
    echo [ERROR] تعذر إنشاء اختصار التشغيل التلقائي.
)
pause
