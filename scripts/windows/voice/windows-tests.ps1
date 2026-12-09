<#
.SYNOPSIS
  Voice Studio validation: run the full backend suite (and the frontend suite) on this Windows machine with
  Windows PowerShell 5.1, logging to backend\data\test_output\voice\windows_tests_*.log.
#>
$ErrorActionPreference = 'Continue'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
$out = Join-Path $Root 'backend\data\test_output\voice'
$ps = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
$t = Join-Path $PSScriptRoot '..\run-tests.ps1'
foreach ($x in @(@('backend', ''), @('frontend', '-Frontend'))) {
    $log = Join-Path $out "windows_tests_$($x[0]).log"
    $a = "-ExecutionPolicy Bypass -File `"$t`" $($x[1])"
    Write-Host "$(Get-Date -Format s) $($x[0]) tests -> $log"
    $p = Start-Process -FilePath $ps -ArgumentList $a -NoNewWindow -Wait -PassThru -RedirectStandardOutput $log -RedirectStandardError "$log.err"
    Write-Host "$(Get-Date -Format s) $($x[0]) exit $($p.ExitCode)"
}
