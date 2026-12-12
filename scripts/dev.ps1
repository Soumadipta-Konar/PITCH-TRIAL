$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Write-Host "Starting PitchTrial backend and frontend..." -ForegroundColor Cyan

$backend = Start-Process -FilePath "$root\backend\.venv\Scripts\uvicorn.exe" `
  -ArgumentList "pitchtrial.api.app:app", "--reload", "--port", "8000" `
  -WorkingDirectory "$root\backend" -PassThru

$frontend = Start-Process -FilePath "npm.cmd" `
  -ArgumentList "run", "dev" `
  -WorkingDirectory "$root\frontend" -PassThru

Write-Host "Backend PID: $($backend.Id) (http://localhost:8000/health)"
Write-Host "Frontend PID: $($frontend.Id) (http://localhost:3000)"
Write-Host "Press Enter to stop both servers..."
Read-Host | Out-Null

Stop-Process -Id $backend.Id -Force -ErrorAction SilentlyContinue
Stop-Process -Id $frontend.Id -Force -ErrorAction SilentlyContinue
