@echo off
cd /d "%~dp0"
echo Building CleanifyX.exe...
python -m PyInstaller --noconfirm --onefile --windowed --name CleanifyX --icon "assets\cleanifyx.ico" --add-data "assets;assets" --collect-all customtkinter app.py
if errorlevel 1 (
    echo.
    echo Build failed! Make sure PyInstaller is installed: pip install pyinstaller
    pause
    exit /b 1
)
echo.
echo Build complete! Output: dist\CleanifyX.exe
