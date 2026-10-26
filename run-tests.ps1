<#
  Run the automated tests.
      .\run-tests.ps1                         # temporary SQLite database
      .\run-tests.ps1 -Postgres "postgresql://postgres:PASSWORD@localhost:5432/hitl_escalation_test"
  The PostgreSQL test database is emptied by the tests: use a separate database, never your demo data.
#>
param([string]$Postgres = "")

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location (Join-Path $Root "backend")
if ($Postgres) { $env:TEST_DATABASE_URL = $Postgres } else { Remove-Item Env:TEST_DATABASE_URL -ErrorAction SilentlyContinue }
& .\.venv\Scripts\python.exe -m pytest -v
