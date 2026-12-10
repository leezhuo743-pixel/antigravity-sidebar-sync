#Requires -Version 5.1
<#
.SYNOPSIS
  Install Antigravity Sidebar Sync plugin into ~/.gemini/config/plugins/sidebar-sync
#>
$ErrorActionPreference = "Stop"

$SourceDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$TargetDir = Join-Path $HOME ".gemini\config\plugins\sidebar-sync"

# Find a real Python 3 executable (avoid Windows Store empty stub)
function Find-Python {
    $candidates = @("python", "python3", "py")
    foreach ($cmd in $candidates) {
        $found = Get-Command $cmd -ErrorAction SilentlyContinue
        if ($found) {
            $exe = $found.Source
            if ($exe -match "WindowsApps") { continue }
            try {
                $ver = & $exe -c "import sys; print(sys.executable)" 2>$null
                if ($LASTEXITCODE -eq 0 -and $ver) {
                    return $ver.Trim()
                }
            } catch {}
        }
    }
    throw "Python 3.10+ not found in PATH. Please install Python 3 first."
}

$PythonExe = (Find-Python) -replace "\\", "/"
Write-Host "Using Python: $PythonExe" -ForegroundColor Cyan

New-Item -ItemType Directory -Force -Path $TargetDir | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $TargetDir "scripts") | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $TargetDir "assets") | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $TargetDir "skills\sidebar-sync") | Out-Null

Copy-Item (Join-Path $SourceDir "plugin.json") (Join-Path $TargetDir "plugin.json") -Force
Copy-Item (Join-Path $SourceDir "README.md") (Join-Path $TargetDir "README.md") -Force
Copy-Item (Join-Path $SourceDir "config.example.json") (Join-Path $TargetDir "config.example.json") -Force
Copy-Item (Join-Path $SourceDir "scripts\sidebar_sync.py") (Join-Path $TargetDir "scripts\sidebar_sync.py") -Force
Copy-Item (Join-Path $SourceDir "assets\logo.svg") (Join-Path $TargetDir "assets\logo.svg") -Force
Copy-Item (Join-Path $SourceDir "skills\sidebar-sync\SKILL.md") (Join-Path $TargetDir "skills\sidebar-sync\SKILL.md") -Force

$ScriptPath = (Join-Path $TargetDir "scripts\sidebar_sync.py") -replace "\\", "/"
$HooksObj = [ordered]@{
    "sidebar-sync-hook" = [ordered]@{
        "PreInvocation" = @(
            [ordered]@{
                "type"    = "command"
                "command" = "`"$PythonExe`" `"$ScriptPath`" pre"
                "timeout" = 10
            }
        )
        "Stop" = @(
            [ordered]@{
                "type"    = "command"
                "command" = "`"$PythonExe`" `"$ScriptPath`" stop"
                "timeout" = 10
            }
        )
    }
}

$HooksJson = $HooksObj | ConvertTo-Json -Depth 6
[System.IO.File]::WriteAllText((Join-Path $TargetDir "hooks.json"), $HooksJson, [System.Text.UTF8Encoding]::new($false))

Write-Host ""
Write-Host "Installed sidebar-sync to: $TargetDir" -ForegroundColor Green
Write-Host "Antigravity discovers plugins automatically (no restart required)."
Write-Host "Run doctor check: `"$PythonExe`" `"$ScriptPath`" --doctor"
