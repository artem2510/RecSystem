@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Запуск Ракурс...
start "Ракурс API" cmd /k "cd backend && set PYTHONIOENCODING=utf-8 && .venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8000"
start "Ракурс UI" cmd /k "cd frontend && npm run dev"
timeout /t 6 /nobreak >nul
start http://localhost:5173
echo.
echo   Сайт:      http://localhost:5173
echo   API docs:  http://127.0.0.1:8000/docs
echo   Демо:      demo@rakurs.app / kino-vechir-2026
echo.
echo Щоб зупинити, закрийте вікна "Ракурс API" і "Ракурс UI".
