@echo off
setlocal
cd /d "%~dp0"

if not exist "venv\Scripts\python.exe" (
    echo [RawSeed] Error: venv\Scripts\python.exe not found.
    echo Please create the virtual environment and install requirements.txt first.
    pause
    exit /b 1
)

set "LAN_IP="
for /f "usebackq delims=" %%I in (`"venv\Scripts\python.exe" -c "import socket; s=socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.settimeout(0.5); s.connect(('8.8.8.8', 80)); print(s.getsockname()[0]); s.close()" 2^>nul`) do set "LAN_IP=%%I"

if not defined LAN_IP (
    for /f "usebackq delims=" %%I in (`"venv\Scripts\python.exe" -c "import socket; print(socket.gethostbyname(socket.gethostname()))" 2^>nul`) do set "LAN_IP=%%I"
)
if not defined LAN_IP set "LAN_IP=127.0.0.1"

echo.
echo  ========================================
echo   RawSeed - Layer 1 Server
echo  ========================================
echo   Local :  http://localhost:8000
echo   Phone :  http://%LAN_IP%:8000
echo  ========================================
echo   Tip: Make sure your phone is on the same
echo   Wi-Fi. If it cannot connect, allow port
echo   8000 on Private networks in Windows Firewall.
echo.

"venv\Scripts\python.exe" -m uvicorn backend.main:app --host 0.0.0.0 --port 8000
echo.
pause
