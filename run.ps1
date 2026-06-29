# Neo One Server — one-click start (Windows)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

Write-Host ""
Write-Host "=== Neo One Server ===" -ForegroundColor Cyan
Write-Host ""

# 1. Python
$python = Get-Command py -ErrorAction SilentlyContinue
if (-not $python) {
    $python = Get-Command python -ErrorAction SilentlyContinue
}
if (-not $python) {
    Write-Host "ERROR: Python is not installed." -ForegroundColor Red
    Write-Host "Install Python 3.10+ from https://www.python.org/downloads/"
    Write-Host "During install, check 'Add python.exe to PATH'."
    exit 1
}

# 2. Virtual environment
if (-not (Test-Path "venv")) {
    Write-Host "Creating Python virtual environment..."
    & py -3 -m venv venv 2>$null
    if (-not (Test-Path "venv")) {
        & python -m venv venv
    }
}

Write-Host "Activating venv..."
& ".\venv\Scripts\Activate.ps1"

Write-Host "Installing dependencies..."
pip install -q -r requirements.txt

# 3. Config
if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host "Created .env from .env.example"
}

if (-not (Test-Path "firebase-service-account.json")) {
    Write-Host ""
    Write-Host "MISSING: firebase-service-account.json" -ForegroundColor Red
    Write-Host ""
    Write-Host "Do this once:"
    Write-Host "  1. Open https://console.firebase.google.com/"
    Write-Host "  2. Select project: neoone-d3486"
    Write-Host "  3. Gear icon -> Project settings -> Service accounts"
    Write-Host "  4. Click 'Generate new private key' -> save the JSON file here as:"
    Write-Host "     server\firebase-service-account.json"
    Write-Host ""
    exit 1
}

# 4. Show laptop IP for modem app
Write-Host ""
Write-Host "Your laptop IP addresses (use one on the modem phone):" -ForegroundColor Green
Get-NetIPAddress -AddressFamily IPv4 |
    Where-Object { $_.IPAddress -notlike "127.*" -and $_.PrefixOrigin -ne "WellKnown" } |
    ForEach-Object { Write-Host ("  http://{0}:8080" -f $_.IPAddress) }

Write-Host ""
Write-Host "Starting server on port 8080..." -ForegroundColor Cyan
Write-Host "Leave this window open. Press Ctrl+C to stop."
Write-Host ""

python -m neo_server
