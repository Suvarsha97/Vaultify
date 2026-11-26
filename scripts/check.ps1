<#
.SYNOPSIS
  Vaultify's quality check: everything that must pass before a push, in one command.

.DESCRIPTION
  Runs, in order, and stops at nothing (so you see every problem at once):
    1. Secrets      .env and database dumps are not tracked by git
    2. Ruff lint    backend code rules
    3. Ruff format  backend code layout
    4. Test DB      the LOCAL test database is reachable and migrated to the latest revision
    5. Pytest       every backend test, on the LOCAL database (never the shared one)
    6. ESLint       frontend code rules
    7. Build        the production frontend build

  Ends with a summary table; the exit code is 0 only if every step passed.

.PARAMETER Fast
  Skip steps 4 and 5 (the slow backend tests): lint, format, ESLint and build only.

.EXAMPLE
  .\scripts\check.ps1
  .\scripts\check.ps1 -Fast
#>
param([switch]$Fast)

$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent $PSScriptRoot
$Backend = Join-Path $Root "backend"
$Frontend = Join-Path $Root "frontend"
$Python = Join-Path $Root ".venv\Scripts\python.exe"
$LocalDb = "postgresql+psycopg://vaultify:vaultify@localhost:5432/vaultify"
$results = New-Object System.Collections.Generic.List[object]

function Invoke-Step([string]$Name, [string]$Folder, [scriptblock]$Command, [string]$Hint) {
  Write-Host ""
  Write-Host "=== $Name ===" -ForegroundColor Cyan
  $started = Get-Date
  Push-Location $Folder
  try {
    & $Command
    $ok = ($LASTEXITCODE -eq 0)
  } catch {
    Write-Host $_ -ForegroundColor Red
    $ok = $false
  } finally {
    Pop-Location
  }
  $seconds = [math]::Round(((Get-Date) - $started).TotalSeconds, 1)
  $results.Add([pscustomobject]@{ Step = $Name; Result = $(if ($ok) { "PASS" } else { "FAIL" }); Seconds = $seconds; Fix = $(if ($ok) { "" } else { $Hint }) })
}

function Skip-Step([string]$Name) {
  $results.Add([pscustomobject]@{ Step = $Name; Result = "SKIP"; Seconds = 0; Fix = "" })
}

if (-not (Test-Path $Python)) {
  Write-Host "No virtual environment at $Python. Create it first (see the README)." -ForegroundColor Red
  exit 1
}

# 1. Secrets must never be in git.
Invoke-Step "Secrets not in git" $Root {
  $tracked = git ls-files | Where-Object { ($_ -match '(^|/)\.env($|\.)' -and $_ -notmatch '\.env\.example$') -or $_ -match '\.dump$' }
  if ($tracked) {
    Write-Host "Tracked by git (must not be):" -ForegroundColor Red
    $tracked | ForEach-Object { Write-Host "  $_" -ForegroundColor Red }
    $global:LASTEXITCODE = 1
  } else {
    Write-Host "No .env or .dump files are tracked."
    $global:LASTEXITCODE = 0
  }
} "git rm --cached <file>, then commit (the file stays on your disk)"

# 2-3. Backend code quality.
Invoke-Step "Ruff lint" $Backend { & $Python -m ruff check . } "ruff check --fix . (then fix what remains by hand)"
Invoke-Step "Ruff format" $Backend { & $Python -m ruff format --check . } "ruff format ."

# 4-5. Backend tests, always on the LOCAL database.
if ($Fast) {
  Skip-Step "Local test database"
  Skip-Step "Backend tests"
} else {
  $savedDb = $env:DATABASE_URL
  $env:DATABASE_URL = $LocalDb
  try {
    Invoke-Step "Local test database" $Backend {
      & $Python -c "import sys; from app.db.session import check_database; sys.exit(0 if check_database() else 1)"
      if ($LASTEXITCODE -ne 0) {
        Write-Host "Local PostgreSQL is not reachable at localhost:5432." -ForegroundColor Red
        return
      }
      & $Python -m app.db.migrate
    } "Start the local PostgreSQL service, then run the check again"
    $dbReady = ($results[$results.Count - 1].Result -eq "PASS")
    if ($dbReady) {
      Invoke-Step "Backend tests" $Backend { & $Python -m pytest -q -p no:cacheprovider } "Read the first failure above; run it alone with: pytest -q tests/<file>.py"
    } else {
      Skip-Step "Backend tests"
    }
  } finally {
    if ($null -eq $savedDb) { Remove-Item Env:DATABASE_URL -ErrorAction SilentlyContinue } else { $env:DATABASE_URL = $savedDb }
  }
}

# 6-7. Frontend.
Invoke-Step "ESLint" $Frontend { npx eslint . } "Fix the files listed above (npx eslint . shows them again)"
Invoke-Step "Frontend build" $Frontend { npm run build } "Read the first error above (usually a wrong import path)"

# Summary.
Write-Host ""
Write-Host "=== Summary ===" -ForegroundColor Cyan
$results | Format-Table Step, Result, Seconds, Fix -AutoSize | Out-String -Width 200 | Write-Host
$failed = @($results | Where-Object { $_.Result -eq "FAIL" })
if ($failed.Count -eq 0) {
  Write-Host "All checks passed. Safe to push." -ForegroundColor Green
  exit 0
}
Write-Host "$($failed.Count) check(s) failed. Fix them before pushing." -ForegroundColor Red
exit 1