@echo off
cd /d "%~dp0"
python -c "import sys, tkinter; assert sys.version_info >= (3,10)" >nul 2>&1
if not errorlevel 1 (
    python studio.py
    if errorlevel 1 pause
    exit /b
)
py -c "import sys, tkinter; assert sys.version_info >= (3,10)" >nul 2>&1
if not errorlevel 1 (
    py studio.py
    if errorlevel 1 pause
    exit /b
)
echo Python 3.10 or newer with Tkinter is required.
pause
