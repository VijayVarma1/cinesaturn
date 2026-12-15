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
# Bring the packaging environment up to backend\requirements.txt (installs only what is missing, e.g. the Poster &
# Banner Studio text libraries uharfbuzz and resvg-py added in 1.0.0).
& $py -m pip install --disable-pip-version-check -q -r (Join-Path $Root 'backend\requirements.txt')
if ($LASTEXITCODE -ne 0) { throw "pip install -r backend\requirements.txt failed ($LASTEXITCODE)" }
$backend = Join-Path $Root 'backend'
$work = Join-Path $backend 'build\pyinstaller'
# Isolated build: only the packaging environment and Windows on PATH, no per-user site-packages. Without this,
# PyInstaller resolved DLLs from other Python installs on PATH (a mismatched libexpat.dll in the first build).
$savedPath = $env:PATH
$savedNoUser = $env:PYTHONNOUSERSITE
$env:PATH = "$BuildEnv;$BuildEnv\Library\bin;$BuildEnv\DLLs;$BuildEnv\Scripts;$env:SystemRoot\System32;$env:SystemRoot;$env:SystemRoot\System32\Wbem"
$env:PYTHONNOUSERSITE = '1'
Push-Location -LiteralPath $backend
try {
    & $py -m PyInstaller --noconfirm --clean --distpath (Join-Path $backend 'dist') --workpath $work 'packaging\cineforge-backend.spec'
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed ($LASTEXITCODE)" }
} finally {
    Pop-Location
    $env:PATH = $savedPath
    $env:PYTHONNOUSERSITE = $savedNoUser
}

# Every bundled binary that also exists in the packaging environment must be byte-identical to one of its copies
# there (conda can hold several builds of the same DLL, e.g. zlib.dll). A binary taken from outside the
# environment (another Python on PATH) fails the build.
$internal = Join-Path $backend 'dist\cineforge-backend\_internal'
$index = @{}
# (PowerShell 5.1 ignores -Include together with -LiteralPath, so filter on the extension explicitly)
$binary = { $_.Extension -eq '.dll' -or $_.Extension -eq '.pyd' }
foreach ($f in (Get-ChildItem -LiteralPath $BuildEnv -Recurse -File -ErrorAction SilentlyContinue | Where-Object $binary)) {
    $key = $f.Name.ToLowerInvariant()
    if (-not $index.ContainsKey($key)) { $index[$key] = @() }
    $index[$key] += $f.FullName
}
$checked = 0; $mismatch = @()
foreach ($dll in (Get-ChildItem -LiteralPath $internal -Recurse -File | Where-Object $binary)) {
    $copies = $index[$dll.Name.ToLowerInvariant()]
    if (-not $copies) { continue }
    $checked++
    $hash = (Get-FileHash -LiteralPath $dll.FullName).Hash
    $same = $copies | Where-Object { (Get-FileHash -LiteralPath $_).Hash -eq $hash }
    if (-not $same) { $mismatch += $dll.Name }
}
if ($mismatch) { throw ("Bundled binaries not found in the packaging environment: " + ($mismatch -join ', ')) }
foreach ($unwanted in 'numpy', 'websockets') {
    if (Test-Path -LiteralPath (Join-Path $internal $unwanted)) { throw "Unexpected package bundled: $unwanted" }
}
Write-Host "DLL check: $checked bundled binaries match the packaging environment." -ForegroundColor Green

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
