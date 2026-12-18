$ErrorActionPreference = "Stop"
$dir = Join-Path $env:LOCALAPPDATA "local-agent"

$uPath = [Environment]::GetEnvironmentVariable("Path", "User")
if ($uPath) {
    $norm = $dir.TrimEnd("\")
    $parts = $uPath.Split(";") | Where-Object { $_.Trim() -ne "" -and $_.TrimEnd("\") -ine $norm }
    [Environment]::SetEnvironmentVariable("Path", ($parts -join ";"), "User")
}

if (Test-Path $dir) {
    Remove-Item -Path $dir -Recurse -Force
}

Write-Output "Uninstalled LOCAL AGENT V1.0."