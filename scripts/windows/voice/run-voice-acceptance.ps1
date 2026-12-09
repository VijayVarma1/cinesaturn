<#
.SYNOPSIS
  Voice Studio: Windows acceptance run with real inference (separate test database and data folder).
.DESCRIPTION
  Runs backend\tools\voice_acceptance.py with the backend environment's Python. Uses the installed voice runtime
  and the benchmark's reference clips (licensed synthetic voices). Output: backend\data\test_output\voice\acceptance\
  (acceptance.json, listening\ pack, exports\, a backup). Ollama must be running for the GPU handover test.
#>
param([string]$BackendPython = (Join-Path $env:USERPROFILE 'miniconda3\envs\cineforge\python.exe'), [switch]$SkipOllama,
      [string]$Exports)
$ErrorActionPreference = 'Continue'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
$out = Join-Path $Root 'backend\data\test_output\voice\acceptance'
$log = Join-Path $Root 'backend\data\test_output\voice\acceptance.log'
$args2 = @("`"$(Join-Path $Root 'backend\tools\voice_acceptance.py')`"", '--runtime', "`"$(Join-Path $Root 'ai-engine\voice')`"",
           '--bench', "`"$(Join-Path $Root 'backend\data\test_output\voice\bench')`"", '--out', "`"$out`"")
if ($SkipOllama) { $args2 += '--skip-ollama' }
if (-not $Exports) { $Exports = Join-Path (Split-Path $Root -Parent) 'CineForge-voice-exports' }   # outside the CineForge folder
if ($Exports) { $args2 += @('--exports', "`"$Exports`"") }
$env:PYTHONUTF8 = '1'
Write-Host "$(Get-Date -Format s) acceptance -> $log"
$p = Start-Process -FilePath $BackendPython -ArgumentList ($args2 -join ' ') -WorkingDirectory (Join-Path $Root 'backend') `
    -NoNewWindow -Wait -PassThru -RedirectStandardOutput $log -RedirectStandardError "$log.err"
Write-Host "$(Get-Date -Format s) acceptance exit $($p.ExitCode)"
