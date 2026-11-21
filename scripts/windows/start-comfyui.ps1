<#
.SYNOPSIS
  Start ComfyUI (image engine) from ai-engine\ComfyUI in the conda env "cineforge-ai" (default http://127.0.0.1:8188).
.DESCRIPTION
  Starts ComfyUI exactly as before (python main.py, its defaults). Changes no ComfyUI, CUDA or PyTorch setting.
#>
param([string]$CondaEnv = 'cineforge-ai')
. (Join-Path $PSScriptRoot '_common.ps1')
Assert-Conda
if (-not (Test-PortFree 8188)) { throw 'Port 8188 is already in use. Is ComfyUI already running?' }
Push-Location -LiteralPath (Join-Path $Root 'ai-engine\ComfyUI')
try { conda run -n $CondaEnv --no-capture-output python main.py } finally { Pop-Location }
