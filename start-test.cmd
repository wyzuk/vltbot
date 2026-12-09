@echo off
setlocal
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0start-test.ps1"
if errorlevel 1 (
    echo.
    echo Could not start the Vaultrix test setup. Read the message above.
    pause
    exit /b 1
)
echo.
pause
