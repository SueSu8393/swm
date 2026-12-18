@echo off
setlocal
cd /d "%~dp0"
if /i "%1"=="--install" (
    python -m pip install -r requirements.txt
)
echo SWM platform: http://127.0.0.1:8000
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
