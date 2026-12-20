# Start FrostWatch Backend (port 8000) and Frontend (port 5173) locally
$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
Push-Location $RepoRoot

Write-Host "Starting FrostWatch Local Backend on http://localhost:8000 ..." -ForegroundColor Cyan
$pythonExe = Join-Path $RepoRoot ".venv\Scripts\python.exe"
$backend = Start-Process -FilePath $pythonExe -ArgumentList "-m", "backend.local_server" -WorkingDirectory $RepoRoot -PassThru -NoNewWindow

# Wait up to 10s for backend port 8000
for ($i = 0; $i -lt 20; $i++) {
    if (Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue) { break }
    Start-Sleep -Milliseconds 500
}

Write-Host "Starting FrostWatch Frontend on http://localhost:5173 ..." -ForegroundColor Cyan
Push-Location (Join-Path $RepoRoot "frontend")
try {
    npm run dev
} finally {
    Pop-Location
    if ($backend -and !$backend.HasExited) {
        Stop-Process -Id $backend.Id -Force
    }
    Pop-Location
}
