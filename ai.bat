@echo off
setlocal EnableDelayedExpansion
set "SCRIPT=%~dp0agent.py"

where py >nul 2>&1
if %errorlevel%==0 (
  py -3 "%SCRIPT%" %*
  exit /b %errorlevel%
)

if exist "%LOCALAPPDATA%\Programs\Python\Launcher\py.exe" (
  "%LOCALAPPDATA%\Programs\Python\Launcher\py.exe" -3 "%SCRIPT%" %*
  exit /b %errorlevel%
)

for /f "delims=" %%P in ('where python 2^>nul') do (
  echo %%P | findstr /I "Microsoft\WindowsApps" >nul
  if errorlevel 1 (
    "%%P" "%SCRIPT%" %*
    exit /b %errorlevel%
  )
)

for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python*") do (
  if exist "%%D\python.exe" (
    "%%D\python.exe" "%SCRIPT%" %*
    exit /b %errorlevel%
  )
)

for /d %%D in ("C:\Python*") do (
  if exist "%%D\python.exe" (
    "%%D\python.exe" "%SCRIPT%" %*
    exit /b %errorlevel%
  )
)

echo Real Python 3 not found. Install it via PowerShell:
echo   winget install --id Python.Python.3.12 -e --source winget
exit /b 1
