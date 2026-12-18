$repoDir = "C:\Users\user\Desktop\Dokumendid\GitHub Projektid"
Set-Location $repoDir
$utf8NoBom = New-Object System.Text.UTF8Encoding($false)

$bat = "@echo off`r`nsetlocal`r`nset `"SCRIPT=%~dp0agent.py`"`r`nwhere py >nul 2>&1 && (py -3 `"%SCRIPT%`" %* & exit /b %errorlevel%)`r`nwhere python >nul 2>&1 && (python `"%SCRIPT%`" %* & exit /b %errorlevel%)`r`necho Python 3 not found in PATH.`r`nexit /b 1`r`n"
[System.IO.File]::WriteAllText((Join-Path $repoDir "agent.bat"), $bat, $utf8NoBom)
[System.IO.File]::WriteAllText((Join-Path $repoDir "ai.bat"), $bat, $utf8NoBom)

$install = @(
  '$ErrorActionPreference = "Stop"',
  '$ProgressPreference = "SilentlyContinue"',
  '$raw = "[https://raw.githubusercontent.com/angro-raja/cmd-localagent/main](https://raw.githubusercontent.com/angro-raja/cmd-localagent/main)"',
  '$dir = Join-Path $env:LOCALAPPDATA "local-agent"',
  'New-Item -ItemType Directory -Force -Path $dir | Out-Null',
  'foreach ($f in @("agent.py", "agent.bat", "ai.bat")) {',
  '    Invoke-WebRequest -Uri "$raw/$f" -OutFile (Join-Path $dir $f) -UseBasicParsing',
  '}',
  '$uPath = [Environment]::GetEnvironmentVariable("Path", "User")',
  '$parts = @(); if ($uPath) { $parts = $uPath.Split(";") | Where-Object { $_.Trim() -ne "" } }',
  '$norm = $dir.TrimEnd("\")',
  'if (-not ($parts | Where-Object { $_.TrimEnd("\") -ieq $norm })) {',
  '    [Environment]::SetEnvironmentVariable("Path", (($parts + $dir) -join ";"), "User")',
  '}',
  'if (-not (($env:Path -split ";") | Where-Object { $_.TrimEnd("\") -ieq $norm })) {',
  '    $env:Path = "$env:Path;$dir"',
  '}',
  'Write-Output "Installed LOCAL AGENT V1.0 to $dir"',
  'Write-Output "Open a new CMD window and run: agent or ai"'
) -join "`r`n"
[System.IO.File]::WriteAllText((Join-Path $repoDir "install.ps1"), $install, $utf8NoBom)