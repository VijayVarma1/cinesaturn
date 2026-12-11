<#
.SYNOPSIS
  Moves (never copies) a model file from one ai-engine\models subfolder to another, e.g. the discovery-test
  checkpoint into checkpoints. Refuses to overwrite.
#>
param([Parameter(Mandatory)][string]$File, [string]$From = 'discovery_test', [string]$To = 'checkpoints')
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
$src = Join-Path $root "ai-engine\models\$From\$File"
$dst = Join-Path $root "ai-engine\models\$To\$File"
if (-not (Test-Path -LiteralPath $src)) { throw "$src not found" }
if (Test-Path -LiteralPath $dst) { throw "$dst already exists" }
Move-Item -LiteralPath $src -Destination $dst
Write-Host "$(Get-Date -Format s) moved $File : $From -> $To"
