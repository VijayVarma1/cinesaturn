<#
.SYNOPSIS
  Phase 11 (character consistency): download IP-Adapter Plus Face for SDXL (owner-approved 2026-11-29, G: only).
.DESCRIPTION
  ip-adapter-plus-face_sdxl_vit-h.safetensors - Apache-2.0 (h94/IP-Adapter, sdxl_models), about 0.85 GB.
  Holds a character's face from an approved reference portrait. It uses the CLIP-ViT-H image encoder that is
  already installed for Phase 7.1, so nothing else is needed. Resumable; an existing complete file is kept.
#>
$ErrorActionPreference = 'Stop'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$Dir = Join-Path $Root 'ai-engine\models\ipadapter'
$Name = 'ip-adapter-plus-face_sdxl_vit-h.safetensors'
$Url = "https://huggingface.co/h94/IP-Adapter/resolve/main/sdxl_models/$Name"
$curl = Join-Path $env:SystemRoot 'System32\curl.exe'
New-Item -ItemType Directory -Force -Path $Dir | Out-Null
$target = Join-Path $Dir $Name
if (Test-Path -LiteralPath $target) { Write-Host "Already present: $Name" -ForegroundColor Green }
else {
    & $curl -L --fail --retry 5 --retry-delay 5 -C - -o "$target.part" $Url
    if ($LASTEXITCODE -ne 0) { throw "Could not download $Name (curl exit $LASTEXITCODE). Run again to resume." }
    Move-Item -LiteralPath "$target.part" -Destination $target
}
$item = Get-Item -LiteralPath $target
"{0} {1:N2} GB" -f $item.Name, ($item.Length / 1GB)
(Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash
