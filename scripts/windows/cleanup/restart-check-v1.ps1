<#
.SYNOPSIS
  Restart test of the installed CineForge 1.0.0 on its real storage root: after the window was closed no process may
  remain; start again, re-run the read-only live checks (the Voice Studio runtime folder must have persisted), then
  close the window gracefully and confirm shutdown. Writes backend\data\test_output\cleanup\restart_report.json.
#>
$ErrorActionPreference = 'Stop'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
$evid = Join-Path $Root 'backend\data\test_output\cleanup'
$inst = Join-Path $env:LOCALAPPDATA 'CineForge AI Studio'
$dataRoot = (Get-Content (Join-Path $env:LOCALAPPDATA 'CineForgeStudio\location.json') -Raw | ConvertFrom-Json).root
$rep = [ordered]@{ checks = @() }
function Check($item, [bool]$ok, $detail) { $script:rep.checks += [ordered]@{ item = $item; status = $(if ($ok) { 'PASS' } else { 'FAIL' }); detail = "$detail" }; Write-Host ("[{0}] {1}: {2}" -f $(if ($ok) { 'PASS' } else { 'FAIL' }), $item, $detail) }
$left = @(Get-Process -Name 'cineforge-desktop', 'cineforge-backend' -ErrorAction SilentlyContinue)
Check 'shutdown: no process left after closing the window' ($left.Count -eq 0) "$($left.Count) processes; runtime.json present: $(Test-Path (Join-Path $dataRoot 'runtime\runtime.json'))"
Start-Process -FilePath (Join-Path $inst 'cineforge-desktop.exe')
$rt = Join-Path $dataRoot 'runtime\runtime.json'
$deadline = (Get-Date).AddSeconds(240)
while (-not (Test-Path $rt) -and (Get-Date) -lt $deadline) { Start-Sleep 2 }
$url = (Get-Content $rt -Raw | ConvertFrom-Json).url
$py = Join-Path $env:USERPROFILE 'miniconda3\envs\cineforge\python.exe'
$lc = Start-Process -FilePath $py -ArgumentList ("`"$(Join-Path $Root 'backend\tools\v1_live_check.py')`" --url $url --root `"$dataRoot`" --out `"$evid`" --tag restart") `
      -NoNewWindow -Wait -PassThru -RedirectStandardOutput (Join-Path $evid 'live_check_restart.log') -RedirectStandardError (Join-Path $evid 'live_check_restart.err')
Get-Content (Join-Path $evid 'live_check_restart.log') | Write-Host
Check 'restart: application starts again; live checks (configuration persisted, libraries empty)' ($lc.ExitCode -eq 0) "exit $($lc.ExitCode); $url"
$d = Get-Process -Name 'cineforge-desktop' -ErrorAction SilentlyContinue | Select-Object -First 1
[void]$d.CloseMainWindow()
$deadline = (Get-Date).AddSeconds(60)
while ((Get-Process -Name 'cineforge-desktop', 'cineforge-backend' -ErrorAction SilentlyContinue) -and (Get-Date) -lt $deadline) { Start-Sleep 2 }
$left = @(Get-Process -Name 'cineforge-desktop', 'cineforge-backend' -ErrorAction SilentlyContinue)
Check 'graceful shutdown after restart' ($left.Count -eq 0 -and -not (Test-Path $rt)) "$($left.Count) processes left"
$rep | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $evid 'restart_report.json') -Encoding utf8
