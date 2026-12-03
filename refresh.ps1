$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

# Prefer system Python or known venv
$Py = if (Test-Path "D:\claude\quant_lab\.venv312\Scripts\python.exe") {
  "D:\claude\quant_lab\.venv312\Scripts\python.exe"
} else {
  "python"
}

$env:PYTHONIOENCODING = "utf-8"
Write-Host "[1/1] Refreshing live macro & arbitrage snapshot..." -ForegroundColor Cyan
& $Py -B "$Root\collector\collect.py"
