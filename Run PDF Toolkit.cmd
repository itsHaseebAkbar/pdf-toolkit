@echo off
setlocal
cd /d "%~dp0"
if exist "%~dp0runtime\python\pythonw.exe" (
    start "" "%~dp0runtime\python\pythonw.exe" -E -s -B "%~dp0app.pyw"
    exit /b
)
where py.exe >nul 2>&1
if not errorlevel 1 (
    py -3 -E -s -B "%~dp0app.pyw"
    if errorlevel 1 pause
    exit /b
)
echo Python 3.11 or newer with Tk is required. This local copy normally includes a runtime.
pause
exit /b 1
