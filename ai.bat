@echo off
setlocal
set "SCRIPT=%~dp0agent.py"
where py >nul 2>&1 && (py -3 "%SCRIPT%" %* & exit /b %errorlevel%)
where python >nul 2>&1 && (python "%SCRIPT%" %* & exit /b %errorlevel%)
echo Python 3 not found in PATH.
exit /b 1