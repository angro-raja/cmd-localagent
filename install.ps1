[CmdletBinding()]
param([switch]$SkipPip, [switch]$Quiet)
$ErrorActionPreference = "Stop"

$srcDir = Split-Path -Parent $MyInvocation.MyCommand.Path
if (-not $srcDir -or -not (Test-Path $srcDir)) { $srcDir = (Get-Location).Path }

$destDir = Join-Path $env:USERPROFILE "local-agent"
New-Item -ItemType Directory -Force -Path $destDir | Out-Null

foreach ($f in @("agent.py", "agent.bat", "ai.bat", "requirements.txt", "README.md", "install.ps1", "uninstall.ps1")) {
    $srcFile = Join-Path $srcDir $f
    if (Test-Path $srcFile) { Copy-Item $srcFile (Join-Path $destDir $f) -Force }
}

if (-not $SkipPip -and (Test-Path (Join-Path $destDir "requirements.txt"))) {
    if (-not $Quiet) { Write-Output "[INFO] Installing Python dependencies..." }
    py -3 -m pip install --upgrade pip | Out-Null
    py -3 -m pip install -r (Join-Path $destDir "requirements.txt")
}

$destNorm = $destDir.TrimEnd("\")
$userParts = @(([Environment]::GetEnvironmentVariable("Path", "User") -split ";") | Where-Object { $_.Trim() -ne "" })
if (-not ($userParts | Where-Object { $_.TrimEnd("\") -ieq $destNorm })) {
    [Environment]::SetEnvironmentVariable("Path", (($userParts + $destDir) -join ";"), "User")
}
if (-not (($env:Path -split ";") | Where-Object { $_.TrimEnd("\") -ieq $destNorm })) {
    $env:Path = "$env:Path;$destDir"
}

if (-not $Quiet) {
    Write-Output "[OK] Installed -> $destDir"
    Write-Output "[INFO] Open a new CLI/terminal window and run: agent  (or ai)"
}
