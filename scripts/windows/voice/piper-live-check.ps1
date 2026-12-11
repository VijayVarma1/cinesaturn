<#
.SYNOPSIS
  Live Piper check on this PC: real downloads (python.org, PyPI, Hugging Face), runtime install, two or three voices,
  real speech, timing, GPU untouched, offline synthesis and a corrupt-model check. Uses
  backend\data\test_output\piper_live only. Report: piper_live_report.json there.
#>
$ErrorActionPreference = 'Continue'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
. (Join-Path $PSScriptRoot '..\_common.ps1')
Assert-Conda
& conda run --no-capture-output -n cineforge python (Join-Path $PSScriptRoot 'piper_live_check.py')
Write-Host "piper live check exit $LASTEXITCODE"
