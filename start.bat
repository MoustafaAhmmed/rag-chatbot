@echo off
chcp 65001 > nul
echo ============================================
echo   مساعد اختبار المواد الهندسية
echo ============================================
echo.

REM Start Ollama in background
echo [1/2] تشغيل Ollama...
start /min cmd /c "ollama serve"
timeout /t 3 /nobreak > nul
echo Ollama يعمل ✓
echo.

REM Start FastAPI
echo [2/2] تشغيل التطبيق...
cd /d "%~dp0backend"
echo.
echo ✅ التطبيق يعمل على: http://localhost:8000
echo افتح المتصفح على العنوان أعلاه
echo لإيقاف التطبيق: اضغط Ctrl+C
echo.
python -m uvicorn main:app --host 0.0.0.0 --port 8000 --reload
