[CmdletBinding()]
param([switch]$Quiet, [switch]$PurgeState)
$ErrorActionPreference = "Stop"

$dirs = @(
    (Join-Path $env:USERPROFILE "local-agent"),
    (Join-Path $env:LOCALAPPDATA "local-agent")
)
if ($PurgeState) {
    $dirs += (Join-Path $env:USERPROFILE ".localagent")
}

$uPath = [Environment]::GetEnvironmentVariable("Path", "User")
if ($uPath) {
    $normDirs = $dirs | ForEach-Object { $_.TrimEnd("\") }
    $parts = $uPath.Split(";") | Where-Object {
        $entry = $_.Trim().TrimEnd("\")
        $entry -ne "" -and ($normDirs -notcontains $entry)
    }
    [Environment]::SetEnvironmentVariable("Path", ($parts -join ";"), "User")
}

foreach ($dir in $dirs) {
    if (Test-Path $dir) {
        Remove-Item -Path $dir -Recurse -Force
        if (-not $Quiet) { Write-Output "[OK] Removed $dir" }
    }
}

if (-not $Quiet) {
    Write-Output "[OK] Uninstalled LOCAL AGENT V3.0."
}
