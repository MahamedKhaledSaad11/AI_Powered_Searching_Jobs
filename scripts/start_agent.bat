@echo off
chcp 65001 >nul
cd /d "%~dp0.."

if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] البيئة الافتراضية .venv غير موجودة. يرجى تثبيت المكتبات أولاً.
    pause
    exit /b 1
)

if not exist ".env" (
    copy ".env.example" ".env" >nul
    echo [INFO] تم إنشاء ملف .env من .env.example — تأكد من وضع مفاتيح Gemini و Telegram بداخله.
)

echo ========================================================
echo   تشغيل خادم رادار وظائف AI على http://127.0.0.1:8765
echo   أبقِ هذه النافذة مفتوحة أو استخدم start_silent.vbs للخلفية
echo ========================================================
".venv\Scripts\python.exe" -m uvicorn backend.app:app --host 127.0.0.1 --port 8765
pause
