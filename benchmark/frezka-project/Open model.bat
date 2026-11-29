@echo off
rem Opens this CAD4Ai project in the browser (needs Python 3; CadQuery for parameter rebuilds and exports).
cd /d "%~dp0"
start "CAD4Ai viewer" /min python viewer\server.py --port 8780 --data .viewer-data --open "%~dp0model\frezka.step"
timeout /t 2 /nobreak >nul
start "" http://127.0.0.1:8780/
