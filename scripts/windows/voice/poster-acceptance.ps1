<#
.SYNOPSIS
  Poster & Banner Studio acceptance: the 10 design scenarios with the real text model and image engine, in
  backend\data\test_output\poster_acceptance (own database and data folder; the studio data root is not used).
#>
$ErrorActionPreference = 'Continue'
. (Join-Path $PSScriptRoot '..\_common.ps1')
Assert-Conda
& conda run --no-capture-output -n cineforge python (Join-Path $PSScriptRoot 'poster_acceptance.py')
Write-Host "poster acceptance exit $LASTEXITCODE"
