$ErrorActionPreference = "Stop"
$TargetDir = Join-Path $HOME ".gemini\config\plugins\sidebar-sync"
if (Test-Path $TargetDir) {
    Remove-Item -Recurse -Force $TargetDir
    Write-Host "Removed $TargetDir" -ForegroundColor Green
} else {
    Write-Host "Plugin directory not found: $TargetDir" -ForegroundColor Yellow
}
