<#
.SYNOPSIS
  Phase 11.8 (optional): install the local image encoder - the second, independent reviewer of frames and clips.
.DESCRIPTION
  1. Installs onnxruntime + numpy (CPU only) into the backend conda environment (requirements-optional.txt).
  2. Downloads DINOv2-small as ONNX (Apache-2.0, about 90 MB) into ai-engine\models\embeddings on this drive,
     as image_encoder.onnx, and writes image_encoder.json next to it. Resumable; an existing file is kept.
  Nothing else changes. Without these files CineForge works exactly as before (the vision model reviews alone).
  Restart the backend afterwards; GET /api/ai/embeddings then reports image_embedding: true.
  For the installed desktop app, set CINEFORGE_EMBEDDING_DIR to the same folder (the installer does not bundle
  onnxruntime yet).
.EXAMPLE
  .\scripts\windows\install-image-encoder.ps1
  .\scripts\windows\install-image-encoder.ps1 -Url <a different DINOv2/SigLIP ONNX export>
#>
param(
    [string]$Url = 'https://huggingface.co/Xenova/dinov2-small/resolve/main/onnx/model.onnx',
    [string]$CondaEnv = 'cineforge'
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot '_common.ps1')
Assert-Conda

$backend = Join-Path $Root 'backend'
conda run -n $CondaEnv --no-capture-output python -m pip install -r (Join-Path $backend 'requirements-optional.txt')
if ($LASTEXITCODE -ne 0) { throw "pip install failed (exit $LASTEXITCODE)." }

$Dir = Join-Path $Root 'ai-engine\models\embeddings'
New-Item -ItemType Directory -Force -Path $Dir | Out-Null
$target = Join-Path $Dir 'image_encoder.onnx'
$curl = Join-Path $env:SystemRoot 'System32\curl.exe'
if (Test-Path -LiteralPath $target) { Write-Host 'Already present: image_encoder.onnx' -ForegroundColor Green }
else {
    & $curl -L --fail --retry 5 --retry-delay 5 -C - -o "$target.part" $Url
    if ($LASTEXITCODE -ne 0) { throw "Could not download the encoder (curl exit $LASTEXITCODE). Check -Url, or run again to resume." }
    Move-Item -LiteralPath "$target.part" -Destination $target
}
$meta = [ordered]@{ name = 'dinov2-small'; size = 224; mean = @(0.485, 0.456, 0.406); std = @(0.229, 0.224, 0.225)
                    licence = 'Apache-2.0'; source = $Url }
$meta | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $Dir 'image_encoder.json') -Encoding UTF8
$item = Get-Item -LiteralPath $target
"{0} {1:N0} MB" -f $item.Name, ($item.Length / 1MB)
(Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash
conda run -n $CondaEnv --no-capture-output python -c "import sys; sys.path.insert(0, r'$backend'); from app.ai.embeddings import status; print(status())"
