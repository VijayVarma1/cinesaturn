<#
.SYNOPSIS
  Phase 11.8 (optional): install the local image encoder - the second, independent reviewer of frames and clips.
.DESCRIPTION
  Model: DINOv2-small (facebook/dinov2-small, Apache-2.0) as ONNX, converted by Xenova (Hugging Face staff) for
  Transformers.js: huggingface.co/Xenova/dinov2-small, file onnx/model.onnx (about 88.5 MB), PINNED to revision
  560a572cedd01ab59cf1a614c2d9673397b65ef2 so the file cannot change under the same URL.

  Integrity: Hugging Face serves the file's SHA-256 (its storage id) in the X-Linked-Etag header. The script reads
  it before downloading and refuses the file unless the downloaded SHA-256 matches it (or -ExpectedSha256, if
  given). The verified hash is recorded in image_encoder.json.

  1. Installs onnxruntime + numpy (CPU only) into the backend conda environment (requirements-optional.txt).
  2. Downloads into ai-engine\models\embeddings on this drive (never the system drive) as image_encoder.onnx and
     writes image_encoder.json. Resumable; an existing verified file is kept.
  Without these files CineForge works exactly as before (the vision model reviews alone). The installed desktop
  app does not include onnxruntime/numpy (packaging excludes numpy), so it cannot use the encoder yet.
.EXAMPLE
  .\scripts\windows\install-image-encoder.ps1
#>
param(
    [string]$Revision = '560a572cedd01ab59cf1a614c2d9673397b65ef2',
    [string]$ExpectedSha256,
    [string]$CondaEnv = 'cineforge'
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot '_common.ps1')
Assert-Conda

$Url = "https://huggingface.co/Xenova/dinov2-small/resolve/$Revision/onnx/model.onnx"
$backend = Join-Path $Root 'backend'
conda run -n $CondaEnv --no-capture-output python -m pip install -r (Join-Path $backend 'requirements-optional.txt')
if ($LASTEXITCODE -ne 0) { throw "pip install failed (exit $LASTEXITCODE)." }

$curl = Join-Path $env:SystemRoot 'System32\curl.exe'
if (-not $ExpectedSha256) {
    $head = & $curl -sI $Url
    $line = $head | Where-Object { $_ -match '^x-linked-etag:' } | Select-Object -First 1
    if (-not $line) { throw "Hugging Face did not report a SHA-256 for $Url. Pass -ExpectedSha256 from the model page." }
    $ExpectedSha256 = ($line -replace '^x-linked-etag:\s*', '' -replace '"', '').Trim()
}
$ExpectedSha256 = $ExpectedSha256.ToUpperInvariant()
if ($ExpectedSha256 -notmatch '^[0-9A-F]{64}$') { throw "Not a SHA-256: $ExpectedSha256" }
Write-Host "Expected SHA-256: $ExpectedSha256"

$Dir = Join-Path $Root 'ai-engine\models\embeddings'
New-Item -ItemType Directory -Force -Path $Dir | Out-Null
$target = Join-Path $Dir 'image_encoder.onnx'
if ((Test-Path -LiteralPath $target) -and ((Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash -eq $ExpectedSha256)) {
    Write-Host 'Already present and verified: image_encoder.onnx' -ForegroundColor Green
} else {
    & $curl -L --fail --retry 5 --retry-delay 5 -C - -o "$target.part" $Url
    if ($LASTEXITCODE -ne 0) { throw "Could not download the encoder (curl exit $LASTEXITCODE). Run again to resume." }
    $got = (Get-FileHash -LiteralPath "$target.part" -Algorithm SHA256).Hash
    if ($got -ne $ExpectedSha256) {
        throw "SHA-256 mismatch: got $got, expected $ExpectedSha256. The file was NOT installed ($target.part kept for inspection)."
    }
    Move-Item -Force -LiteralPath "$target.part" -Destination $target
}
$item = Get-Item -LiteralPath $target
$meta = [ordered]@{ name = 'dinov2-small (Xenova ONNX)'; size = 224; resize = 256
                    mean = @(0.485, 0.456, 0.406); std = @(0.229, 0.224, 0.225)
                    licence = 'Apache-2.0 (facebook/dinov2-small)'; source = $Url; sha256 = $ExpectedSha256
                    bytes = $item.Length }
# UTF-8 WITHOUT a byte-order mark (Set-Content -Encoding UTF8 adds one in Windows PowerShell 5.1)
[System.IO.File]::WriteAllText((Join-Path $Dir 'image_encoder.json'), ($meta | ConvertTo-Json),
                               (New-Object System.Text.UTF8Encoding $false))
"{0} {1:N1} MB, SHA-256 verified {2}" -f $item.Name, ($item.Length / 1MB), $ExpectedSha256
