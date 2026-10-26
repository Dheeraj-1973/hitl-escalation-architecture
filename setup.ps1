<#
  One-time setup for Windows PowerShell.
  Run from the project folder:
      Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
      .\setup.ps1
  Optional: pass your PostgreSQL password so .env is filled in for you:
      .\setup.ps1 -PostgresPassword "your-password"
  Use -SQLite to skip PostgreSQL and use a local SQLite file (quick demo only).
#>
param(
    [string]$PostgresPassword = "",
    [string]$PostgresUser = "postgres",
    [string]$Database = "hitl_escalation",
    [switch]$SQLite
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Backend = Join-Path $Root "backend"
Set-Location $Backend

Write-Host "`n== 1/5 Checking Python 3.12 ==" -ForegroundColor Cyan
$py = $null
try { $v = & py -3.12 --version 2>$null; if ($LASTEXITCODE -eq 0) { $py = @("py", "-3.12") } } catch {}
if (-not $py) {
    try { $v = & python --version 2>$null; if ($v -match "3\.1[2-9]") { $py = @("python") } } catch {}
}
if (-not $py) {
    Write-Host "Python 3.12 was not found. Install it from https://www.python.org/downloads/ and tick 'Add python.exe to PATH'." -ForegroundColor Red
    exit 1
}
Write-Host "Using: $($py -join ' ')"

Write-Host "`n== 2/5 Creating virtual environment (backend\.venv) ==" -ForegroundColor Cyan
if (-not (Test-Path ".venv")) {
    if ($py.Count -gt 1) { & $py[0] $py[1] -m venv .venv } else { & $py[0] -m venv .venv }
}
$VenvPy = Join-Path $Backend ".venv\Scripts\python.exe"

Write-Host "`n== 3/5 Installing dependencies ==" -ForegroundColor Cyan
& $VenvPy -m pip install --upgrade pip
& $VenvPy -m pip install -r requirements-dev.txt
if ($LASTEXITCODE -ne 0) { Write-Host "Dependency installation failed. Try: pip install -r requirements-lock.txt" -ForegroundColor Red; exit 1 }

Write-Host "`n== 4/5 Creating backend\.env ==" -ForegroundColor Cyan
if (-not (Test-Path ".env")) {
    $content = Get-Content ".env.example" -Raw
    if ($SQLite) {
        $content = $content -replace "(?m)^DATABASE_URL=postgresql.*$", "DATABASE_URL="
    } elseif ($PostgresPassword) {
        $enc = [uri]::EscapeDataString($PostgresPassword)
        $content = $content -replace "postgres:YOUR_PASSWORD@localhost:5432/hitl_escalation", "${PostgresUser}:${enc}@localhost:5432/${Database}"
    }
    Set-Content -Path ".env" -Value $content -Encoding UTF8
    Write-Host "Created backend\.env"
} else {
    Write-Host "backend\.env already exists - left unchanged."
}
$envText = Get-Content ".env" -Raw
if ($envText -match "(?m)^DATABASE_URL=.*YOUR_PASSWORD") {
    Write-Host "Edit backend\.env and replace YOUR_PASSWORD with your PostgreSQL password, then run this script again." -ForegroundColor Yellow
    exit 0
}

Write-Host "`n== 5/5 Preparing the database ==" -ForegroundColor Cyan
if (-not $SQLite -and $envText -match "(?m)^DATABASE_URL=postgresql") {
    $psql = Get-Command psql -ErrorAction SilentlyContinue
    if ($psql) {
        if ($PostgresPassword) { $env:PGPASSWORD = $PostgresPassword }
        $exists = & psql -U $PostgresUser -h localhost -tAc "SELECT 1 FROM pg_database WHERE datname='$Database'" 2>$null
        if ($exists -ne "1") {
            & psql -U $PostgresUser -h localhost -c "CREATE DATABASE $Database;"
        } else { Write-Host "Database '$Database' already exists." }
        Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue
    } else {
        Write-Host "psql is not on PATH. Create the database once in pgAdmin (name: $Database), then continue." -ForegroundColor Yellow
    }
}
& $VenvPy -m app.init_db
if ($LASTEXITCODE -ne 0) { exit 1 }

Write-Host "`nSetup complete. Start the app with: .\run.ps1" -ForegroundColor Green
