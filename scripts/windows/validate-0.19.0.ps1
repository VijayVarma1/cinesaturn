<#
.SYNOPSIS
  0.19.0 production validation, Windows part: image encoder, nomic-embed-text, a probe of both, and the test suites.
.DESCRIPTION
  1. install-image-encoder.ps1 (pinned revision, SHA-256 verified against Hugging Face; G: only)
  2. ollama pull nomic-embed-text (Apache-2.0, ~274 MB), and record its digest
  3. tools.validation.probe_0190 with a TEMPORARY database (never the real one): encoder load + CPU inference,
     local embeddings, keyword vs semantic search through the API, every outbound connection recorded
  4. Reviewer calibration on the real frames and clips of projects #19-#25 (read-only; database copied to a temp
     folder): DINOv2 similarities and the real qwen2.5vl clip check, against hand-set ground truth
  5. backend tests and frontend tests on this machine
  Everything is logged to backend\data\test_output\validation_0190\. Nothing in your projects is changed.
.EXAMPLE
  .\scripts\windows\validate-0.19.0.ps1
#>
param([string]$CondaEnv = 'cineforge', [switch]$SkipTests,
      [string]$AppRoot = (Join-Path $env:LOCALAPPDATA 'CineForgeStudio'))
. (Join-Path $PSScriptRoot '_common.ps1')
Assert-Conda
$backend = Join-Path $Root 'backend'
$out = Join-Path $backend 'data\test_output\validation_0190'
New-Item -ItemType Directory -Force -Path $out | Out-Null
Start-Transcript -LiteralPath (Join-Path $out 'validate.log') -Force | Out-Null
try {
    Write-Host '== 1. Image encoder' -ForegroundColor Cyan
    & (Join-Path $PSScriptRoot 'install-image-encoder.ps1') -CondaEnv $CondaEnv

    Write-Host '== 2. nomic-embed-text' -ForegroundColor Cyan
    ollama pull nomic-embed-text
    if ($LASTEXITCODE -ne 0) { throw 'ollama pull failed - is Ollama running?' }
    ollama list | Tee-Object -FilePath (Join-Path $out 'ollama_list.txt')
    ollama --version | Tee-Object -FilePath (Join-Path $out 'ollama_version.txt')

    Write-Host '== 3. Probe (temporary database)' -ForegroundColor Cyan
    Push-Location $backend
    try {
        conda run -n $CondaEnv --no-capture-output python -m tools.validation.probe_0190
        if ($LASTEXITCODE -ne 0) { throw "Probe failed (exit $LASTEXITCODE)." }
    } finally { Pop-Location }

    Write-Host '== 4. Reviewer calibration (read-only, real frames and clips)' -ForegroundColor Cyan
    Push-Location $backend
    try {
        conda run -n $CondaEnv --no-capture-output python -m tools.validation.calibrate_reviewers --app-root $AppRoot --vision
        if ($LASTEXITCODE -ne 0) { throw "Calibration failed (exit $LASTEXITCODE)." }
    } finally { Pop-Location }

    if (-not $SkipTests) {
        Write-Host '== 5. Tests' -ForegroundColor Cyan
        & (Join-Path $PSScriptRoot 'run-tests.ps1') -CondaEnv $CondaEnv *>&1 | Tee-Object -FilePath (Join-Path $out 'backend_tests.txt')
        & (Join-Path $PSScriptRoot 'run-tests.ps1') -Frontend *>&1 | Tee-Object -FilePath (Join-Path $out 'frontend_tests.txt')
    }
    nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv | Tee-Object -FilePath (Join-Path $out 'gpu.txt')
    Write-Host "Done. Results in $out" -ForegroundColor Green
} finally {
    Stop-Transcript | Out-Null
}
