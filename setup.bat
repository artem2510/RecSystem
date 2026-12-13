@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
echo === Ракурс: встановлення ===

where python >nul 2>nul || (echo Потрібен Python 3.11+ & exit /b 1)
where npm >nul 2>nul || (echo Потрібен Node.js 18+ & exit /b 1)

cd backend
if not exist .venv (
  echo [1/5] Створення віртуального середовища
  python -m venv .venv || exit /b 1
)
echo [2/5] Встановлення Python-залежностей
rem SQLAlchemy без C-розширень: Windows Smart App Control блокує непідписані DLL
set DISABLE_SQLALCHEMY_CEXT=1
.venv\Scripts\python -m pip install -q --upgrade pip
.venv\Scripts\python -m pip install -q --no-binary sqlalchemy sqlalchemy || exit /b 1
.venv\Scripts\python -m pip install -q -r requirements.txt || exit /b 1
.venv\Scripts\python -m pip install -q -r requirements-ml.txt || echo   (Sentence-BERT недоступний — система працюватиме в режимі TF-IDF)

if not exist .env (
  copy .env.example .env >nul
  for /f %%k in ('.venv\Scripts\python -c "import secrets; print(secrets.token_urlsafe(48))"') do (
    powershell -NoProfile -Command "(Get-Content .env) -replace '^SECRET_KEY=.*', 'SECRET_KEY=%%k' | Set-Content -Encoding utf8 .env"
  )
)

echo [3/5] Завантаження MovieLens і мовної моделі
set PYTHONIOENCODING=utf-8
.venv\Scripts\python -m pipeline.download || exit /b 1

echo [4/5] Створення бази даних
if not exist data\rakurs.db .venv\Scripts\python -m pipeline.seed_db || exit /b 1

cd ..\frontend
echo [5/5] Встановлення залежностей фронтенду
call npm install --silent || exit /b 1

echo.
echo Готово. Запуск: start.bat
endlocal
