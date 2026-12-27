@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo [Error] 虚拟环境不存在，请先运行: python -m venv .venv ^&^& .venv\Scripts\pip install -r requirements.txt
    pause
    exit /b 1
)
echo 正在以前台调试模式启动 BiliNote (http://127.0.0.1:8000) ...
start "" "http://127.0.0.1:8000"
".venv\Scripts\python.exe" run.py
pause
