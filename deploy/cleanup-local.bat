@echo off
setlocal
cd /d "%~dp0"

echo.
echo   DSH local cleanup
echo   ----------------------------------------------------------
echo   Running: cleanup-local.ps1 %*
echo.

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0cleanup-local.ps1" %*
set "RC=%ERRORLEVEL%"

echo.
if not "%RC%"=="0" echo   Exit code: %RC%
echo   ----------------------------------------------------------
pause
endlocal
exit /b %RC%
