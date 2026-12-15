<#
.SYNOPSIS
  Poster & Banner Studio Phase 0: text-free SDXL artwork + Real-ESRGAN x4plus upscale through ComfyUI, timed, with GPU
  memory. Also checks that uharfbuzz and resvg-py import in the backend environment. Writes only to
  backend\data\test_output\poster_phase0.
#>
$ErrorActionPreference = 'Continue'
. (Join-Path $PSScriptRoot '..\_common.ps1')
Assert-Conda
& conda run --no-capture-output -n cineforge python -m pip install --disable-pip-version-check uharfbuzz==0.57.0 resvg-py==0.5.0
& conda run --no-capture-output -n cineforge python -c "import uharfbuzz, resvg_py; print('shaping libs OK', uharfbuzz.__version__)"
& conda run --no-capture-output -n cineforge python (Join-Path $PSScriptRoot 'upscale_live_check.py')
Write-Host "poster phase0 check exit $LASTEXITCODE"
