# VastuNetra - one-time setup on a new computer.
#   Run from the project folder:   powershell -ExecutionPolicy Bypass -File .\setup.ps1
# Needs Python 3.10+ and Node.js 18+ installed. Safe to run again (skips what is already done).
# Passwords are typed here and saved only in .env on this computer (never on GitHub).
param(
    [string]$AdminPassword,
    [string]$DemoPassword
)
$ErrorActionPreference = "Continue"   # rely on exit codes (PS 5.1 treats tool messages on stderr as errors)
$Root = $PSScriptRoot
$Venv = Join-Path $Root ".venv"
$Py = Join-Path $Venv "Scripts\python.exe"
$EnvFile = Join-Path $Root ".env"

function Step($text) { Write-Host "`n==> $text" -ForegroundColor Cyan }
function Fail($text) { Write-Host "`nSETUP STOPPED: $text" -ForegroundColor Red; exit 1 }
function Run-Checked($exe, [string[]]$arguments, $what) {
    & $exe @arguments
    if ($LASTEXITCODE -ne 0) { Fail "$what failed (see the messages above)." }
}
function Test-Password($p) { return ($p.Length -ge 8) -and ($p -match "[A-Za-z]") -and ($p -match "[0-9]") }
function Ask-Password($label, $given) {
    $p = $given
    while (-not (Test-Password $p)) {
        if ($p) { Write-Host "  Needs at least 8 characters with a letter and a number." -ForegroundColor Yellow }
        $p = Read-Host "  Type the $label password"
    }
    return $p
}

# 1. Python and Node.js
Step "Checking Python and Node.js"
$SysPy = $null
foreach ($cand in @("py -3.12", "py -3", "python")) {
    $parts = $cand.Split(" ")
    try {
        $ver = & $parts[0] @($parts[1..9] | Where-Object { $_ }) -c "import sys; print('%d.%d' % sys.version_info[:2])" 2>$null
        if ($LASTEXITCODE -eq 0 -and $ver -and [version]$ver -ge [version]"3.10") { $SysPy = $parts; break }
    } catch { }
}
if (-not (Test-Path $Py) -and -not $SysPy) { Fail "Python 3.10 or newer was not found. Install it from python.org (tick 'Add to PATH')." }
if (-not (Get-Command npm -ErrorAction SilentlyContinue)) { Fail "Node.js was not found. Install the LTS version from nodejs.org." }
Write-Host "  OK"

# 2. Python packages
if (-not (Test-Path $Py)) {
    Step "Creating the Python environment (.venv)"
    & $SysPy[0] @($SysPy[1..9] | Where-Object { $_ }) -m venv $Venv
    if ($LASTEXITCODE -ne 0) { Fail "Could not create .venv." }
}
Step "Installing backend packages (first time takes a few minutes)"
Run-Checked $Py @("-m", "pip", "install", "--quiet", "--disable-pip-version-check", "-r", (Join-Path $Root "requirements.txt")) "pip install"

# 3. Website packages
Step "Installing website packages (first time takes a few minutes)"
Push-Location (Join-Path $Root "frontend")
try { npm install --no-fund --no-audit; if ($LASTEXITCODE -ne 0) { Fail "npm install failed." } } finally { Pop-Location }

# 4. .env (settings + passwords, stays on this computer)
if (Test-Path $EnvFile) {
    Step ".env already exists - keeping it"
} else {
    Step "Creating .env (database file + passwords for this computer)"
    $admin = Ask-Password "Admin" $AdminPassword
    $demo = Ask-Password "demo accounts (PM, Engineer, Worker)" $DemoPassword
    $secret = & $Py -c "import secrets; print(secrets.token_urlsafe(48))"
    $jwt = & $Py -c "import secrets; print(secrets.token_urlsafe(48))"
    $dbPath = (Join-Path $Root "vastunetra_demo.db").Replace("\", "/")
    $lines = Get-Content (Join-Path $Root ".env.example") | ForEach-Object {
        if ($_ -like "SECRET_KEY=*") { "SECRET_KEY=$secret" }
        elseif ($_ -like "JWT_SECRET_KEY=*") { "JWT_SECRET_KEY=$jwt" }
        elseif ($_ -like "DATABASE_URL=*") { "DATABASE_URL=sqlite:///$dbPath" }
        elseif ($_ -like "ADMIN_PASSWORD=*") { "ADMIN_PASSWORD=$admin" }
        elseif ($_ -like "DEMO_PASSWORD=*") { "DEMO_PASSWORD=$demo" }
        else { $_ }
    }
    [System.IO.File]::WriteAllLines($EnvFile, [string[]]$lines, (New-Object System.Text.UTF8Encoding $false))
    Write-Host "  Saved (SQLite database file: vastunetra_demo.db)"
}

# 5. Database, admin, demo project
Push-Location (Join-Path $Root "backend")
try {
    Step "Creating the database tables"
    Run-Checked $Py @("-m", "flask", "db", "upgrade") "Database setup"
    Step "Creating the Admin account"
    Run-Checked $Py @("-m", "flask", "seed-admin") "Creating the admin"
    Step "Creating the demo project, demo users and photos"
    $out = & $Py -m flask seed-demo 2>&1 | Out-String
    if ($LASTEXITCODE -ne 0 -and $out -notmatch "already exists") { Write-Host $out; Fail "Creating the demo data failed." }
    if ($out -match "already exists") { Write-Host "  Demo data already exists - keeping it" } else { Write-Host $out.Trim() }

    # 6. AI analysis of the demo photos (only if the AI part is installed - it is large and optional)
    & $Py -c "import torch, vastunetra_ai" 2>$null
    if ($LASTEXITCODE -eq 0) {
        Step "Running the AI on the demo photos"
        Run-Checked $Py @("-m", "flask", "ai-worker", "--once") "AI analysis"
    } else {
        Write-Host "`n  Note: the AI part (~2 GB) is not installed, so photos will wait in 'AI analysis'." -ForegroundColor Yellow
        Write-Host "  To add it later, see 'AI' in README.md. Everything else works without it." -ForegroundColor Yellow
    }
} finally { Pop-Location }

$adminEmail = (Get-Content $EnvFile | Where-Object { $_ -like "ADMIN_EMAIL=*" }) -replace "^ADMIN_EMAIL=", ""
Write-Host "`nSETUP COMPLETE" -ForegroundColor Green
Write-Host "  Start the app:  powershell -ExecutionPolicy Bypass -File .\start.ps1"
Write-Host "  Then open http://localhost:5173 and log in with:"
Write-Host "    Admin:            $adminEmail  (ADMIN_PASSWORD in .env)"
Write-Host "    Project Manager:  pm@demo.vastunetra.test        (DEMO_PASSWORD in .env)"
Write-Host "    Site Engineer:    engineer@demo.vastunetra.test  (DEMO_PASSWORD in .env)"
Write-Host "    Worker:           worker@demo.vastunetra.test    (DEMO_PASSWORD in .env)"
