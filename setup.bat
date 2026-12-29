@echo off
cd /d "%~dp0"
python -m venv .venv || goto :fail
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt || goto :fail
choice /m "Install voice support (larger download)"
if errorlevel 2 goto :model
where llama-server >nul 2>nul
if not errorlevel 1 goto :download
if exist bin\llama-server.exe goto :download
choice /m "Install llama.cpp to run the model on this PC (choose N for cloud-only use)"
if errorlevel 2 goto :done
winget install llama.cpp || goto :fail
:download
pip install -r requirements-voice.txt || goto :fail
:model
choice /m "Download the local model now (several GB, choose N for cloud-only use)"
if errorlevel 2 goto :done
python -m piko --download-model || goto :fail
:done
echo.
echo Setup finished. Double-click run.bat
pause
exit /b 0
:fail
echo.
echo Setup failed. Check that Python 3.10+ is installed and the internet is working, then run setup.bat again.
pause
exit /b 1
