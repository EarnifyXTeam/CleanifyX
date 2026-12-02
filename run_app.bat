@echo off
cd /d "%~dp0"
python app.py
if errorlevel 1 (
    echo.
    echo Failed to launch Temp ^& Cache Cleaner. Make sure Python 3 is installed.
    pause
)
