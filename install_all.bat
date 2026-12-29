@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe python -m venv .venv || goto :fail
set PY=.venv\Scripts\python.exe
%PY% -m pip install --upgrade pip || goto :fail
%PY% -m pip install -r requirements.txt -r requirements-voice.txt || goto :fail
%PY% -m pip check || goto :fail
if exist bin\llama-server.exe goto :model
where llama-server >nul 2>nul
if not errorlevel 1 goto :model
winget install llama.cpp || goto :fail
echo llama.cpp installed. Close this window and run install_all.bat again.
pause
exit /b 0
:model
%PY% -m piko --download-model || goto :fail
%PY% -m piko.verify --speech || goto :fail
pause
exit /b 0
:fail
echo Something failed. Read the messages above, then run this again.
pause
exit /b 1
