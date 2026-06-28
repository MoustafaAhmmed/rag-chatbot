@echo off
chcp 65001 > nul
echo ============================================
echo   تثبيت مساعد اختبار المواد الهندسية
echo ============================================
echo.

REM Check Python
python --version > nul 2>&1
if errorlevel 1 (
    echo [خطأ] Python غير مثبت!
    echo يرجى تحميل Python من: https://www.python.org/downloads/
    echo تأكد من تفعيل "Add Python to PATH" أثناء التثبيت
    pause
    exit /b 1
)

echo [1/4] Python موجود ✓
echo.

REM Install dependencies
echo [2/4] جاري تثبيت المكتبات...
cd /d "%~dp0backend"
pip install -r requirements.txt
if errorlevel 1 (
    echo [خطأ] فشل تثبيت المكتبات
    pause
    exit /b 1
)
echo تم تثبيت المكتبات ✓
echo.

REM Check Ollama
echo [3/4] فحص Ollama...
ollama --version > nul 2>&1
if errorlevel 1 (
    echo [تنبيه] Ollama غير مثبت!
    echo يرجى تحميله من: https://ollama.com/download
    echo بعد التثبيت شغّل: ollama pull llama3.2
    echo ثم شغّل: ollama pull nomic-embed-text
    pause
    exit /b 1
)
echo Ollama موجود ✓
echo.

REM Pull models
echo [4/4] جاري تحميل موديلات Ollama...
echo هذا قد يأخذ وقتاً في أول مرة...
ollama pull llama3.2
ollama pull nomic-embed-text
echo تم تحميل الموديلات ✓
echo.

echo ============================================
echo   تم التثبيت بنجاح!
echo   لتشغيل التطبيق: شغّل start.bat
echo ============================================
pause
