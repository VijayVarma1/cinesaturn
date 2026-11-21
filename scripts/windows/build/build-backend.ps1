<#
.SYNOPSIS
  Package the FastAPI backend as backend\dist\cineforge-backend\ (PyInstaller, onedir) and smoke-test it.
.DESCRIPTION
  Uses the packaging environment created by setup-build-tools.ps1. The smoke test starts the packaged service on a
  throw-away storage folder under the build output, checks /api/health, and stops it. Your real data is not used.
#>
. (Join-Path $PSScriptRoot '_build-common.ps1')
$py = Join-Path $BuildEnv 'python.exe'
if (-not (Test-Path $py)) { throw "Packaging environment not found at $BuildEnv. Run setup-build-tools.ps1 first." }
$backend = Join-Path $Root 'backend'
$work = Join-Path $backend 'build\pyinstaller'
Push-Location -LiteralPath $backend
try {
    & $py -m PyInstaller --noconfirm --clean --distpath (Join-Path $backend 'dist') --workpath $work 'packaging\cineforge-backend.spec'
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed ($LASTEXITCODE)" }
} finally { Pop-Location }

$exe = Join-Path $backend 'dist\cineforge-backend\cineforge-backend.exe'
Write-Host ("Built: $exe, version " + (& $exe version))
$smoke = Join-Path $backend 'build\smoke-home'
if (Test-Path $smoke) { Remove-Item -Recurse -Force -LiteralPath $smoke }   # build output only, never user data
$psi = New-Object System.Diagnostics.ProcessStartInfo
$psi.FileName = $exe
$psi.Arguments = "--home `"$smoke`" serve --watch-stdin"
$psi.UseShellExecute = $false; $psi.RedirectStandardInput = $true; $psi.RedirectStandardOutput = $true; $psi.CreateNoWindow = $true
$p = [System.Diagnostics.Process]::Start($psi)
$line = $null; $deadline = (Get-Date).AddSeconds(120)
while ((Get-Date) -lt $deadline) {
    $line = $p.StandardOutput.ReadLine()
    if ($null -eq $line -or $line -like 'CINEFORGE_*') { break }
}
if ($line -notlike 'CINEFORGE_READY*') { $p.Kill(); throw "Smoke test failed: $line" }
$info = $line.Substring(16) | ConvertFrom-Json
$h = Invoke-RestMethod -Uri ($info.url + '/api/health') -TimeoutSec 15
Write-Host ("Smoke test: " + $info.url + " health=" + $h.status + " schema=" + $h.schema_revision + " workflows=" + $h.workflows) -ForegroundColor Green
$p.StandardInput.WriteLine('shutdown'); $p.StandardInput.Close()
if (-not $p.WaitForExit(30000)) { $p.Kill(); throw 'Smoke test: the service did not stop within 30 s.' }
Write-Host ("Stopped cleanly (exit " + $p.ExitCode + ").") -ForegroundColor Green
