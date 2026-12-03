$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

# Add portable Node runtime to PATH if system node is missing
if (Test-Path "$Root\.runtime\node\node.exe") {
  $env:PATH = "$Root\.runtime\node;$env:PATH"
}

& "$Root\refresh.ps1"

Write-Host "[Starting] POLYMACRO Terminal on http://localhost:3100 ..." -ForegroundColor Green
& "$Root\.runtime\node\npm.cmd" run dev
