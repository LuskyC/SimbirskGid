@echo off
chcp 65001 >nul
setlocal EnableExtensions
cd /d "%~dp0"
title Симбирск Гид

rem Запуск сайта на этом компьютере для проверки: http://localhost:8000
rem Нужен только Python 3.11+ (python.org). Node.js необязателен: готовый интерфейс уже лежит в frontend\dist.

set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY (
  where python >nul 2>nul && set "PY=python"
)
if not defined PY goto :nopython
%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>nul || goto :nopython

rem Окружение ссылается на конкретный Python. Если его удалили или обновили, окружение
rem перестаёт запускаться ("did not find executable"): тогда создаём его заново.
if exist "backend\.venv\Scripts\python.exe" (
  "backend\.venv\Scripts\python.exe" -c "import sys" >nul 2>nul
  if errorlevel 1 (
    echo Окружение Python устарело: Python был переустановлен или обновлён. Создаю окружение заново...
    rmdir /s /q "backend\.venv"
  )
)
if not exist "backend\.venv\Scripts\python.exe" (
  echo [1/3] Создаю окружение Python в backend\.venv ...
  %PY% -m venv backend\.venv || goto :fail
)
set "VPY=%CD%\backend\.venv\Scripts\python.exe"

echo [2/3] Проверяю библиотеки. В первый раз скачивается около 40 МБ, это 1-5 минут...
"%VPY%" -m pip install --disable-pip-version-check --timeout 30 --retries 2 --progress-bar on -r backend\requirements.txt || goto :fail

where npm >nul 2>nul
if not errorlevel 1 (
  echo       Найден Node.js: пересобираю интерфейс...
  pushd frontend
  if not exist node_modules call npm ci --no-audit --no-fund
  call npm run build
  if errorlevel 1 echo       Не удалось пересобрать, использую готовую сборку.
  popd
)
if not exist "frontend\dist\index.html" goto :nodist

rem Если сайт уже запущен в другом окне, Windows позволяет обоим слушать порт 8000,
rem и часть запросов обрабатывает старая версия. Перед запуском проверяем порт.
set "BUSY="
for /f "tokens=5" %%p in ('netstat -ano -p tcp ^| findstr /r /c:":8000 .*LISTENING"') do set "BUSY=1"
if defined BUSY (
  echo.
  echo Порт 8000 уже занят: похоже, сайт уже запущен в другом окне. Процессы:
  for /f "tokens=5" %%p in ('netstat -ano -p tcp ^| findstr /r /c:":8000 .*LISTENING"') do tasklist /fi "PID eq %%p" /nh
  choice /c 12 /n /m "Нажмите 1, чтобы остановить их и запустить новую версию, или 2, чтобы выйти: "
  if errorlevel 2 goto :eof
  for /f "tokens=5" %%p in ('netstat -ano -p tcp ^| findstr /r /c:":8000 .*LISTENING"') do taskkill /PID %%p /F >nul 2>nul
  timeout /t 2 /nobreak >nul
)

echo.
echo [3/3] Сайт:    http://localhost:8000
echo       Админка: http://localhost:8000/admin   (первый вход: create-admin.bat)
echo       Остановить: закройте это окно или нажмите Ctrl+C
echo.
start "" cmd /c "timeout /t 4 >nul & start http://localhost:8000"
cd backend
"%VPY%" -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-server-header
goto :eof

:nopython
echo Не найден Python 3.11 или новее.
echo Установите его с https://www.python.org/downloads/ (галочка "Add python.exe to PATH") и запустите файл снова.
pause
exit /b 1

:nodist
echo Нет готового интерфейса frontend\dist. Установите Node.js 20+ (https://nodejs.org) и запустите файл снова.
pause
exit /b 1

:fail
echo.
echo Что-то пошло не так, текст ошибки выше. Пришлите его в чат.
pause
exit /b 1
