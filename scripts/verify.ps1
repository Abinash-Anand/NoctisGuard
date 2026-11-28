# Native Windows equivalent of verify.sh (no MSYS dependency).
param([ValidateSet('all','backend','frontend')][string]$Track = 'all')
$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
$python = Join-Path $repo '.venv/Scripts/python.exe'
function Check($Name, [scriptblock]$Action) {
    Write-Host "Checking $Name"
    & $Action
    if ($LASTEXITCODE -ne 0) { throw "$Name failed with exit code $LASTEXITCODE" }
}
Push-Location $repo
try {
    if ($Track -in @('all','backend')) {
        Check 'contract JSON' { & $python -c "import pathlib,json; [json.loads(p.read_text(encoding='utf-8')) for p in pathlib.Path('contracts').rglob('*.json')]; print('Contracts valid')" }
        Check 'Python compilation' { & $python -m compileall -q backend/app backend/pipeline }
        Push-Location backend
        try {
            Check 'unit tests' { & $python -m pytest -q }
            Check 'WebSocket and integration smoke' { & $python tests/smoke_ws.py }
        } finally { Pop-Location }
    }
    if ($Track -in @('all','frontend')) {
        Check 'frontend build' { npm --prefix frontend run build }
    }
    Write-Host "VERIFY ($Track): PASS"
} finally { Pop-Location }
