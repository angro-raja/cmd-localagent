[CmdletBinding()]
param([switch]$SkipPip, [switch]$Quiet)
$ErrorActionPreference = "Stop"

$repoRaw = "https://raw.githubusercontent.com/angro-raja/cli-localagent/main"
$files = @(
    "agent.py",
    "agent.bat",
    "ai.bat",
    "requirements.txt",
    "README.md",
    "install.ps1",
    "uninstall.ps1",
    "localagent/__init__.py",
    "localagent/agent.py",
    "localagent/config.py",
    "localagent/git_ops.py",
    "localagent/llm.py",
    "localagent/memory.py",
    "localagent/repomap.py",
    "localagent/tools.py",
    "localagent/ui.py"
)

$srcDir = if ($MyInvocation.MyCommand.Path) { Split-Path -Parent $MyInvocation.MyCommand.Path } else { $null }
$destDir = Join-Path $env:USERPROFILE "local-agent"
New-Item -ItemType Directory -Force -Path $destDir | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $destDir "localagent") | Out-Null

foreach ($f in $files) {
    $destFile = Join-Path $destDir ($f -replace "/", "\")
    $destParent = Split-Path -Parent $destFile
    if (-not (Test-Path $destParent)) {
        New-Item -ItemType Directory -Force -Path $destParent | Out-Null
    }
    $localFile = if ($srcDir) { Join-Path $srcDir ($f -replace "/", "\") } else { $null }

    if ($localFile -and (Test-Path $localFile)) {
        Copy-Item $localFile $destFile -Force
    } else {
        if (-not $Quiet) { Write-Output "[INFO] Downloading $f..." }
        Invoke-WebRequest -Uri "$repoRaw/$f" -OutFile $destFile -UseBasicParsing
    }
}

if (-not $SkipPip -and (Test-Path (Join-Path $destDir "requirements.txt"))) {
    if (-not $Quiet) { Write-Output "[INFO] Installing Python dependencies..." }
    if (Get-Command py -ErrorAction SilentlyContinue) {
        py -3 -m pip install --upgrade pip | Out-Null
        py -3 -m pip install -r (Join-Path $destDir "requirements.txt")
    } elseif (Get-Command python -ErrorAction SilentlyContinue) {
        python -m pip install --upgrade pip | Out-Null
        python -m pip install -r (Join-Path $destDir "requirements.txt")
    } else {
        Write-Warning "Python 3 not found in PATH. Install Python 3.10+ and run: pip install -r `"$destDir\requirements.txt`""
    }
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
    Write-Output "[OK] Installed LOCAL AGENT V3.0 -> $destDir"
    Write-Output "[INFO] Open a new terminal window and run: agent  (or ai)"
    Write-Output "[INFO] Tip: run 'agent --doctor' to verify Ollama, Git, AST & API keys."
}
