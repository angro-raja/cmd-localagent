[CmdletBinding()]
param([switch]$SkipPip, [switch]$Quiet)
$ErrorActionPreference = "Stop"

function Test-RealPython {
    param([string]$Exe, [string[]]$PrefixArgs = @())
    if (-not $Exe) { return $null }
    if ($Exe -match "\\Microsoft\\WindowsApps\\") { return $null }
    try {
        $out = & $Exe @PrefixArgs -c "import sys; print(sys.executable)" 2>$null
        if ($LASTEXITCODE -eq 0 -and $out) {
            $resolved = ($out | Select-Object -Last 1).ToString().Trim()
            if ($resolved -and (Test-Path $resolved)) {
                return $resolved
            }
        }
    } catch {
        return $null
    }
    return $null
}

function Find-RealPython {
    # 1. Check py launcher in PATH
    $pyCmd = Get-Command py -ErrorAction SilentlyContinue
    if ($pyCmd) {
        $found = Test-RealPython -Exe $pyCmd.Source -PrefixArgs @("-3")
        if ($found) { return $found }
    }

    # 2. Check python / python3 in PATH (ignoring Microsoft Store alias stub)
    foreach ($name in @("python", "python3")) {
        $cmd = Get-Command $name -ErrorAction SilentlyContinue
        if ($cmd) {
            $found = Test-RealPython -Exe $cmd.Source
            if ($found) { return $found }
        }
    }

    # 3. Check standard Windows Launcher location
    $launcher = Join-Path $env:LOCALAPPDATA "Programs\Python\Launcher\py.exe"
    if (Test-Path $launcher) {
        $found = Test-RealPython -Exe $launcher -PrefixArgs @("-3")
        if ($found) { return $found }
    }

    # 4. Search common Python install directories (newest version first)
    $searchGlobs = @(
        (Join-Path $env:LOCALAPPDATA "Programs\Python\Python*\python.exe"),
        "C:\Program Files\Python*\python.exe",
        "C:\Python*\python.exe"
    )
    $candidates = @()
    foreach ($glob in $searchGlobs) {
        $candidates += Get-ChildItem -Path $glob -ErrorAction SilentlyContinue | Sort-Object FullName -Descending
    }
    foreach ($cand in $candidates) {
        $found = Test-RealPython -Exe $cand.FullName
        if ($found) { return $found }
    }
    return $null
}

function Add-ToUserPath {
    param([string]$Dir)
    if (-not $Dir -or -not (Test-Path $Dir)) { return }
    $norm = $Dir.TrimEnd("\")
    $userParts = @(([Environment]::GetEnvironmentVariable("Path", "User") -split ";") | Where-Object { $_.Trim() -ne "" })
    if (-not ($userParts | Where-Object { $_.TrimEnd("\") -ieq $norm })) {
        [Environment]::SetEnvironmentVariable("Path", (($userParts + $Dir) -join ";"), "User")
    }
    if (-not (($env:Path -split ";") | Where-Object { $_.TrimEnd("\") -ieq $norm })) {
        $env:Path = "$env:Path;$Dir"
    }
}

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

$pythonExe = Find-RealPython
if (-not $pythonExe) {
    Write-Warning "Real Python 3 executable not found (Windows Store stub was ignored)."
    Write-Output "[HINT] Install Python 3.12 via PowerShell:"
    Write-Output "       winget install --id Python.Python.3.12 -e --source winget"
    if (-not $SkipPip) {
        throw "Python 3 is required to install dependencies. Install it and re-run this script."
    }
} else {
    $pyDir = Split-Path -Parent $pythonExe
    $pyScripts = Join-Path $pyDir "Scripts"
    if (-not $Quiet) { Write-Output "[OK] Using Python: $pythonExe" }
    Add-ToUserPath $pyDir
    Add-ToUserPath $pyScripts

    if (-not $SkipPip -and (Test-Path (Join-Path $destDir "requirements.txt"))) {
        if (-not $Quiet) { Write-Output "[INFO] Installing Python dependencies..." }
        & $pythonExe -m pip install --upgrade pip --disable-pip-version-check | Out-Null
        if ($LASTEXITCODE -ne 0) {
            Write-Warning "pip upgrade failed (continuing with existing pip)."
        }
        & $pythonExe -m pip install -r (Join-Path $destDir "requirements.txt") --disable-pip-version-check
        if ($LASTEXITCODE -ne 0) {
            throw "Failed to install Python dependencies from requirements.txt."
        }
        # Quick import sanity check
        $checkCode = "import ollama, litellm, rich, prompt_toolkit, tree_sitter, tree_sitter_language_pack; print('ALL_IMPORTS_OK')"
        $chk = & $pythonExe -c $checkCode 2>&1
        if ($LASTEXITCODE -eq 0 -and ($chk -match "ALL_IMPORTS_OK")) {
            if (-not $Quiet) { Write-Output "[OK] All Python dependencies verified." }
        } else {
            Write-Warning "Dependency verification reported: $chk"
        }
    }
}

Add-ToUserPath $destDir

if (-not $Quiet) {
    Write-Output ""
    Write-Output "[OK] Installed LOCAL AGENT V3.0 -> $destDir"
    if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
        Write-Output "[OPTIONAL] Install Git:    winget install --id Git.Git -e --source winget"
    }
    if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) {
        Write-Output "[OPTIONAL] Install Ollama: winget install --id Ollama.Ollama -e --source winget"
    }
    Write-Output "[INFO] Open a new terminal window and run: agent  (or ai)"
    Write-Output "[INFO] Run 'agent --doctor' to verify Ollama, Git, AST & API keys."
}
