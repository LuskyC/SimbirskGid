@echo off
chcp 65001 >nul
setlocal EnableExtensions
cd /d "%~dp0backend"
title Симбирск Гид: новый администратор

if not exist ".venv\Scripts\python.exe" (
  echo Сначала один раз запустите start-site.bat
  pause
  exit /b 1
)
echo Создание администратора админки. Пароль не короче 12 символов, при вводе не отображается.
echo После создания появится QR-код: отсканируйте его в Яндекс Ключе (или введите ключ вручную).
echo.
set /p "LOGIN=Логин (латиница, например anna): "
".venv\Scripts\python.exe" -m app.cli create-user "%LOGIN%" --role admin
echo.
pause
