<#
.SYNOPSIS
  Phase 11.1: run the animated-video feasibility test in the local ComfyUI (movement clip + lip-sync clip).
.DESCRIPTION
  Needs ComfyUI running (start-comfyui.ps1, restarted after download-video-models.ps1). Checks nodes and model files
  first, then generates two short clips from the lighthouse film's frames and records time and GPU memory.
  CineForge itself is not changed. Expect 10-60 minutes in total on an RTX 3060.
.EXAMPLE
  .\scripts\windows\run-video-feasibility.ps1            # both clips
  .\scripts\windows\run-video-feasibility.ps1 -Check     # only check that everything is in place
  .\scripts\windows\run-video-feasibility.ps1 -Only motion
#>
param([ValidateSet('motion', 'lipsync')][string]$Only, [switch]$Check, [string]$CondaEnv = 'cineforge')
. (Join-Path $PSScriptRoot '_common.ps1')
Assert-Conda
$extra = @()
if ($Only) { $extra += @('--only', $Only) }
if ($Check) { $extra += '--check' }
Push-Location -LiteralPath (Join-Path $Root 'backend')
try { conda run -n $CondaEnv --no-capture-output python -m tools.video_feasibility @extra } finally { Pop-Location }
