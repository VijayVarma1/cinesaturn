<#
.SYNOPSIS
  Start the CineForge web UI (Vite dev server), default http://localhost:5174.
#>
param([int]$Port = 5174)
. (Join-Path $PSScriptRoot '_common.ps1')
if (-not (Get-Command npm -ErrorAction SilentlyContinue)) { throw 'npm was not found on PATH (Node.js is required).' }
Push-Location -LiteralPath (Join-Path $Root 'frontend')
try { npm run dev -- --port $Port } finally { Pop-Location }
