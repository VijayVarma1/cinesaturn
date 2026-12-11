<#
.SYNOPSIS
  Run the CineForge backend tests on this Windows machine (real FFmpeg 8.1, Windows fonts, Windows SAPI).
.DESCRIPTION
  The tests never touch backend\cineforge.db or backend\data: they use a temporary folder that is removed afterwards.
  -RenderOnly runs just the real-FFmpeg rendering tests (cards, labels, subtitles in 16:9, 9:16 and 1:1), which
  catch Windows-only rendering defects like those found in Phase 7.2.
  -Frontend runs the frontend component tests (Vitest) instead; run `npm ci` in frontend\ once first.
.EXAMPLE
  .\scripts\windows\run-tests.ps1
  .\scripts\windows\run-tests.ps1 -RenderOnly
  .\scripts\windows\run-tests.ps1 -Frontend
  .\scripts\windows\run-tests.ps1 -Only tests/test_piper.py
#>
param([switch]$RenderOnly, [switch]$Frontend, [string]$CondaEnv = 'cineforge', [string[]]$Only = @())
. (Join-Path $PSScriptRoot '_common.ps1')
if ($Frontend) {
    Push-Location -LiteralPath (Join-Path $Root 'frontend')
    try {
        if (-not (Test-Path -LiteralPath 'node_modules\vitest')) {
            Write-Host 'Vitest is not installed yet. Run "npm ci" in the frontend folder first.' -ForegroundColor Yellow
            exit 1
        }
        npm test
        $code = $LASTEXITCODE
    } finally { Pop-Location }
    if ($code -eq 0) { Write-Host 'All frontend tests passed.' -ForegroundColor Green } else { Write-Host "Frontend tests failed (exit $code)." -ForegroundColor Red }
    exit $code
}
Assert-Conda
$targets = @()
if ($RenderOnly) { $targets = @('tests/test_render_text_layout.py', 'tests/test_final.py', 'tests/test_editing.py') }
if ($Only.Count) { $targets = $Only }   # e.g. -Only tests/test_piper.py
$ff = Get-Command ffmpeg -ErrorAction SilentlyContinue
if ($ff) { Write-Host ("FFmpeg: " + $ff.Source) } else { Write-Host 'FFmpeg not on PATH: rendering tests will be skipped.' -ForegroundColor Yellow }
Push-Location -LiteralPath (Join-Path $Root 'backend')
try {
    conda run -n $CondaEnv --no-capture-output python -m pytest -q -p no:cacheprovider @targets
    $code = $LASTEXITCODE
} finally { Pop-Location }
if ($code -eq 0) { Write-Host 'All tests passed.' -ForegroundColor Green } else { Write-Host "Tests failed (exit $code)." -ForegroundColor Red }
exit $code
