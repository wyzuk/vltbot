@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    py -3 -m venv .venv
    if errorlevel 1 goto :failure
)
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto :failure
if not exist ".env" copy /y ".env.example" ".env" >nul
if errorlevel 1 goto :failure
echo Ready. Configure .env once, then double-click start-test.cmd to start the website, public tunnel, and bot.
pause
exit /b 0
:failure
echo Setup failed. Check Python and the messages above, then run setup.cmd again.
pause
exit /b 1
