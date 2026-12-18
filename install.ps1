$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
$raw = "https://raw.githubusercontent.com/angro-raja/cmd-localagent/main"
$dir = Join-Path $env:LOCALAPPDATA "local-agent"

New-Item -ItemType Directory -Force -Path $dir | Out-Null

foreach ($f in @("agent.py", "agent.bat", "ai.bat")) {
    Invoke-WebRequest -Uri "$raw/$f" -OutFile (Join-Path $dir $f) -UseBasicParsing
}

$uPath = [Environment]::GetEnvironmentVariable("Path", "User")
$parts = @()
if ($uPath) {
    $parts = $uPath.Split(";") | Where-Object { $_.Trim() -ne "" }
}
$norm = $dir.TrimEnd("\")
if (-not ($parts | Where-Object { $_.TrimEnd("\") -ieq $norm })) {
    [Environment]::SetEnvironmentVariable("Path", (($parts + $dir) -join ";"), "User")
}
if (-not (($env:Path -split ";") | Where-Object { $_.TrimEnd("\") -ieq $norm })) {
    $env:Path = "$env:Path;$dir"
}

Write-Output "Installed LOCAL AGENT V1.0 to $dir"
Write-Output "Open a new CMD window and run: agent or ai"