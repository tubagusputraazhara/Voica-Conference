@echo off
setlocal
TITLE Voica AI Server 8002

set "AI_PORT=8002"
set "HEALTH=http://127.0.0.1:%AI_PORT%/health"
set "PATH=%~dp0ffmpeg\bin;%PATH%"
set "PYTHONIOENCODING=utf-8"
cd /d "%~dp0scripts"

echo =======================================================
echo   VOICA AI SERVER  -  http://127.0.0.1:%AI_PORT%
echo =======================================================

:: Already running? Then there is nothing to start.
curl -s -m 5 "%HEALTH%" 2>nul | findstr /c:"resnet34" >nul
if not errorlevel 1 (
    echo.
    echo [OK] Server AI sudah menyala di port %AI_PORT%. Tidak perlu dijalankan lagi.
    goto :end
)

netstat -ano | findstr /r /c:"127.0.0.1:%AI_PORT% .*LISTENING" >nul
if not errorlevel 1 (
    echo.
    echo [ERROR] Port %AI_PORT% sudah dipakai, tetapi server AI tidak menjawab.
    echo Kalau baru saja dinyalakan, tunggu 2 menit lalu coba lagi.
    echo Kalau tetap begini, tutup jendela server AI yang lama.
    goto :end
)

:: Use the first Python that has every library, including pyannote (ResNet-34).
set "PY="
call :try "%LOCALAPPDATA%\Microsoft\WindowsApps\python.exe"
call :try "%~dp0scripts\.venv\Scripts\python.exe"
call :try "%~dp0.venv\Scripts\python.exe"
if not defined PY (
    echo.
    echo [ERROR] Tidak ada Python yang punya semua library AI.
    echo Jalankan: pip install -r requirements.txt -r requirements-experiment.txt
    goto :end
)

echo Python : %PY%
echo Tunggu sampai muncul "Application startup complete", sekitar 1-2 menit.
echo Jangan tutup jendela ini selama aplikasi dipakai. Ctrl+C untuk berhenti.
echo.
"%PY%" -m uvicorn api_server:app --host 127.0.0.1 --port %AI_PORT%

:end
echo.
pause
exit /b

:try
if defined PY exit /b
if not exist "%~1" exit /b
"%~1" -c "import importlib.util as u,sys; sys.exit(not all(u.find_spec(m) for m in ('uvicorn','fastapi','torch','speechbrain','faster_whisper','pyannote','pyannote.audio')))" >nul 2>&1
if not errorlevel 1 set "PY=%~1"
exit /b
