<#
.SYNOPSIS
  Start the CineForge backend (FastAPI) on http://127.0.0.1:8000.
.DESCRIPTION
  Production mode (default) runs WITHOUT auto-reload, so editing files never restarts the server and never
  interrupts generation or rendering. Use -Dev only while changing backend code.
.EXAMPLE
  .\scripts\windows\start-backend.ps1
  .\scripts\windows\start-backend.ps1 -Dev
#>
param([switch]$Dev, [int]$Port = 8000, [string]$CondaEnv = 'cineforge')
. (Join-Path $PSScriptRoot '_common.ps1')
Assert-Conda
if (-not (Test-PortFree $Port)) { throw "Port $Port is already in use. Is the backend already running? Check with check-health.ps1." }
$uvArgs = @('run', '-n', $CondaEnv, '--no-capture-output', 'python', '-m', 'uvicorn', 'main:app', '--host', '127.0.0.1', '--port', "$Port")
if ($Dev) { $uvArgs += '--reload'; Write-Host 'DEVELOPMENT mode: auto-reload ON (any .py change restarts the server and stops running jobs).' -ForegroundColor Yellow }
else { Write-Host 'Production mode: auto-reload OFF.' -ForegroundColor Green }
Write-Host "Backend: http://127.0.0.1:$Port   logs: backend\data\logs\cineforge.log"
Push-Location -LiteralPath (Join-Path $Root 'backend')
try { conda @uvArgs } finally { Pop-Location }
