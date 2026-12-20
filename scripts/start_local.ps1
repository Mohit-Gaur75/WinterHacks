# Start FrostWatch Backend (port 8000) and Frontend (port 5173) locally
$ErrorActionPreference = "Stop"

Write-Host "Starting FrostWatch Local Backend on http://localhost:8000 ..." -ForegroundColor Cyan
$backend = Start-Process -FilePath ".\.venv\Scripts\python.exe" -ArgumentList "-m", "backend.local_server" -PassThru -NoNewWindow

Write-Host "Starting FrostWatch Frontend on http://localhost:5173 ..." -ForegroundColor Cyan
Push-Location frontend
try {
    npm run dev
} finally {
    Pop-Location
    if ($backend -and !$backend.HasExited) {
        Stop-Process -Id $backend.Id -Force
    }
}
