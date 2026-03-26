@echo off
chcp 65001 >nul
REM Переход в папку, где лежит этот bat (можно запускать двойным щелчком из Проводника).
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo Сначала создайте окружение: python -m venv .venv
    echo Затем: .venv\Scripts\pip install -r requirements.txt
    pause
    exit /b 1
)

REM Запуск бота через интерпретатор из venv.
call ".venv\Scripts\activate.bat"
python -m bot.main
echo.
echo.
echo Окно можно закрыть или нажмите любую клавишу...
pause
