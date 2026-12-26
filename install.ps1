[CmdletBinding()]
param([switch]$SkipPip, [switch]$Quiet)
$ErrorActionPreference = "Stop"

$repoRaw = "https://raw.githubusercontent.com/angro-raja/cli-localagent/main"
$files = @("agent.py", "agent.bat", "ai.bat", "requirements.txt", "README.md", "install.ps1", "uninstall.ps1")

$srcDir = if ($MyInvocation.MyCommand.Path) { Split-Path -Parent $MyInvocation.MyCommand.Path } else { $null }
$destDir = Join-Path $env:USERPROFILE "local-agent"
New-Item -ItemType Directory -Force -Path $destDir | Out-Null

foreach ($f in $files) {
    $destFile = Join-Path $destDir $f
    $localFile = if ($srcDir) { Join-Path $srcDir $f } else { $null }

    if ($localFile -and (Test-Path $localFile)) {
        Copy-Item $localFile $destFile -Force
    } else {
        if (-not $Quiet) { Write-Output "[INFO] Downloading $f..." }
        Invoke-WebRequest -Uri "$repoRaw/$f" -OutFile $destFile -UseBasicParsing
    }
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
    Write-Output "[OK] Installed LOCAL AGENT V2.0 -> $destDir"
    Write-Output "[INFO] Open a new terminal window and run: agent  (or ai)"
}
