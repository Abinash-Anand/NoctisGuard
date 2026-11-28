# Starts the demo: the backend on port 8000 and, if it exists, the front end on port 5173.
# Each runs in its own PowerShell window; close the windows to stop them.
# Usage (from the repo root):  .\start.ps1
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$py = Join-Path $root '.venv\Scripts\python.exe'

if (-not (Test-Path $py)) {
    Write-Host 'No .venv found. Set it up first:' -ForegroundColor Yellow
    Write-Host '  python -m venv .venv'
    Write-Host '  .venv\Scripts\python -m pip install -r backend\requirements.txt'
    exit 1
}

$backendDir = Join-Path $root 'backend'
Start-Process powershell -WorkingDirectory $backendDir -ArgumentList @(
    '-NoExit', '-Command', "& '$py' -m uvicorn app.main:app --port 8000"
)
Write-Host 'Backend:   http://localhost:8000/api/health'

$frontendDir = Join-Path $root 'frontend'
if (Test-Path (Join-Path $frontendDir 'package.json')) {
    if (-not (Test-Path (Join-Path $frontendDir 'node_modules'))) {
        Write-Host 'Installing front-end packages (first run only)...'
        npm --prefix $frontendDir install --no-audit --no-fund
    }
    Start-Process powershell -WorkingDirectory $frontendDir -ArgumentList @('-NoExit', '-Command', 'npm run dev')
    Write-Host 'Front end: http://localhost:5173'
} else {
    Write-Host 'No front end in this checkout yet (frontend/package.json missing). Backend only.'
}
