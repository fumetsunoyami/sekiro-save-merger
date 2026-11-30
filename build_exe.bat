@echo off
REM ============================================================
REM  Build SekiroSaveMerger.exe (portable, single file, no console)
REM  Output: dist\SekiroSaveMerger.exe
REM ============================================================
setlocal
cd /d "%~dp0"

echo [1/2] Installing build dependencies...
python -m pip install --upgrade pyside6 pyinstaller
if errorlevel 1 goto error

echo [2/2] Building exe...
python -m PyInstaller --noconfirm --clean --onefile --windowed --name SekiroSaveMerger --add-data "assets;assets" --exclude-module tkinter sekiro_merger_gui.py
if errorlevel 1 goto error

echo.
echo Done! Portable exe: %~dp0dist\SekiroSaveMerger.exe
pause
exit /b 0

:error
echo.
echo Build FAILED.
pause
exit /b 1
