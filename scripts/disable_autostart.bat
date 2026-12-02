@echo off
chcp 65001 >nul
set "SHORTCUT=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\AI_Job_Radar.lnk"

if exist "%SHORTCUT%" (
    del "%SHORTCUT%"
    echo [OK] تم إلغاء التشغيل التلقائي لرادار الوظائف من بدء الويندوز.
) else (
    echo [INFO] التشغيل التلقائي غير مفعّل حالياً.
)
pause
