@echo off
setlocal
cd /d "%~dp0"
set "PY=python"
python -c "import sys, tkinter; assert sys.version_info >= (3,10)" >nul 2>&1
if errorlevel 1 set "PY=py -3"
%PY% -c "import sys, tkinter; assert sys.version_info >= (3,10)" >nul 2>&1
if errorlevel 1 (
 echo Python 3.10 or newer with Tkinter is required to BUILD the editor.
 exit /b 1
)
%PY% -m PyInstaller --version >nul 2>&1
if errorlevel 1 (
 echo Install build requirements with: %PY% -m pip install -r requirements-build.txt
 exit /b 1
)
%PY% -m PyInstaller --noconfirm --clean --windowed --onedir --name VisualXcodeStudio --icon app.ico --add-data "app.ico;." --add-data "Demo;Demo" --add-data "apple_gate.py;." --add-data "source_buffer.py;." --add-data "apple_validation.yml;." --add-data "simulator_workflow.yml;." --add-data "remote_index_workflow.yml;." --add-data "signed_workflow.yml;." --add-data "remote_index.py;." studio.py
if errorlevel 1 exit /b 1
if not exist "dist\VisualXcodeStudio\VisualXcodeStudio.exe" exit /b 1
exit /b 0
