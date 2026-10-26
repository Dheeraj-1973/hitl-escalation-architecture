<#
  Start the backend (which also serves the dashboard) and open the browser.
      .\run.ps1            # http://localhost:8000
      .\run.ps1 -Seed      # also evaluate the 23 demo scenarios first
  Stop the server with Ctrl+C.
#>
param([switch]$Seed, [int]$Port = 8000)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location (Join-Path $Root "backend")
$VenvPy = ".\.venv\Scripts\python.exe"
if (-not (Test-Path $VenvPy)) { Write-Host "Run .\setup.ps1 first." -ForegroundColor Red; exit 1 }

if ($Seed) { & $VenvPy -m app.init_db --seed }

Start-Job -ScriptBlock { param($p) Start-Sleep -Seconds 3; Start-Process "http://localhost:$p" } -ArgumentList $Port | Out-Null
Write-Host "Dashboard: http://localhost:$Port    API docs: http://localhost:$Port/docs" -ForegroundColor Green
& $VenvPy -m uvicorn app.main:app --reload --port $Port
