@echo off
chcp 65001 >nul
title SHORTS FABRIKASI - SINEMATIK AI STUDIO
cd /d "%~dp0"

echo [1/3] ComfyUI Sunucusu Kontrol Ediliyor (Port 8188)...
powershell -NoProfile -Command "if (Get-NetTCPConnection -LocalPort 8188 -ErrorAction SilentlyContinue) { exit 0 } else { exit 1 }"
if %errorlevel%==0 (
    echo [OK] ComfyUI zaten arka planda calisiyor.
) else (
    echo [1/3] ComfyUI Sunucusu Baslatiliyor...
    start "ComfyUI Server" cmd /k "cd /d C:\ShortsFabrikasi\ComfyUI && venv\Scripts\python.exe main.py --listen 127.0.0.1 --port 8188"
)

echo [2/3] ComfyUI API hazir olana kadar bekleniyor...
:BEKLE
timeout /t 2 /nobreak >nul
powershell -NoProfile -Command "try { $r = Invoke-WebRequest -Uri 'http://127.0.0.1:8188/system_stats' -UseBasicParsing -TimeoutSec 2; if ($r.StatusCode -eq 200) { exit 0 } else { exit 1 } } catch { exit 1 }"
if %errorlevel% neq 0 goto BEKLE
echo [OK] ComfyUI Sunucusu hazir!

echo [3/3] Shorts Fabrikasi Web Arayuzu (app.py) Baslatiliyor...
cd /d C:\ShortsFabrikasi\otomasyon
venv\Scripts\streamlit.exe run app.py --server.port 8501
pause