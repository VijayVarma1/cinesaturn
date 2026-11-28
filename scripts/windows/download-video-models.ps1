<#
.SYNOPSIS
  Phase 11.1: download the local video models for the animated-video feasibility test (owner-approved, G: only).
.DESCRIPTION
  Movement (image-to-video): Wan2.2 TI2V-5B          - Apache-2.0 (Wan-AI/Wan2.2-TI2V-5B)
  Lip sync (speech-to-video): Wan2.2 S2V-14B fp8      - Apache-2.0 (Wan-AI/Wan2.2-S2V-14B)
  Shared: UMT5-XXL fp8 text encoder, Wan VAEs, wav2vec2 audio encoder, lightx2v 4-step LoRA.
  Files come from the Comfy-Org repackaged repositories on Hugging Face (ComfyUI's own model sources).
  About 35 GB. Resumable: run it again after an interruption and it continues where it stopped. Existing complete
  files are kept. Nothing outside the CineForge ai-engine folder is touched; no ComfyUI setting is changed.
.EXAMPLE
  .\scripts\windows\download-video-models.ps1
#>
$ErrorActionPreference = 'Stop'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$Models = Join-Path $Root 'ai-engine\models'                   # CineForge's model folder (extra_model_paths.yaml)
$ComfyModels = Join-Path $Root 'ai-engine\ComfyUI\models'      # audio_encoders is only searched here
$W22 = 'https://huggingface.co/Comfy-Org/Wan_2.2_ComfyUI_Repackaged/resolve/main/split_files'
$W21 = 'https://huggingface.co/Comfy-Org/Wan_2.1_ComfyUI_repackaged/resolve/main/split_files'

$files = @(
    @{ Name = 'wan2.2_ti2v_5B_fp16.safetensors'; Dir = "$Models\diffusion_models"; Urls = @("$W22/diffusion_models/wan2.2_ti2v_5B_fp16.safetensors"); Role = 'movement model (5B)' },
    @{ Name = 'wan2.2_vae.safetensors'; Dir = "$Models\vae"; Urls = @("$W22/vae/wan2.2_vae.safetensors"); Role = 'VAE for the 5B model' },
    @{ Name = 'umt5_xxl_fp8_e4m3fn_scaled.safetensors'; Dir = "$Models\text_encoders"; Urls = @("$W22/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors", "$W21/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors"); Role = 'text encoder (both models)' },
    @{ Name = 'wan2.2_s2v_14B_fp8_scaled.safetensors'; Dir = "$Models\diffusion_models"; Urls = @("$W22/diffusion_models/wan2.2_s2v_14B_fp8_scaled.safetensors"); Role = 'lip-sync model (14B, fp8)' },
    @{ Name = 'wan_2.1_vae.safetensors'; Dir = "$Models\vae"; Urls = @("$W22/vae/wan_2.1_vae.safetensors", "$W21/vae/wan_2.1_vae.safetensors"); Role = 'VAE for the lip-sync model' },
    @{ Name = 'wav2vec2_large_english_fp16.safetensors'; Dir = "$ComfyModels\audio_encoders"; Urls = @("$W22/audio_encoders/wav2vec2_large_english_fp16.safetensors"); Role = 'speech encoder for lip sync' },
    @{ Name = 'wan2.2_t2v_lightx2v_4steps_lora_v1.1_high_noise.safetensors'; Dir = "$Models\loras"; Urls = @("$W22/loras/wan2.2_t2v_lightx2v_4steps_lora_v1.1_high_noise.safetensors"); Role = '4-step speed-up for lip sync' }
)

$curl = Join-Path $env:SystemRoot 'System32\curl.exe'
if (-not (Test-Path -LiteralPath $curl)) { throw 'curl.exe was not found in System32 (it is part of Windows 10/11).' }
$drive = (Get-Item -LiteralPath $Root).PSDrive
if ($drive.Free -lt 45GB) { throw ("Only {0:N1} GB free on {1}: - about 45 GB is needed." -f ($drive.Free / 1GB), $drive.Name) }

$manifest = @()
foreach ($f in $files) {
    New-Item -ItemType Directory -Force -Path $f.Dir | Out-Null
    $target = Join-Path $f.Dir $f.Name
    $part = "$target.part"
    if (Test-Path -LiteralPath $target) {
        Write-Host ("Already present: {0}" -f $f.Name) -ForegroundColor Green
    } else {
        $ok = $false
        foreach ($url in $f.Urls) {
            Write-Host ("Downloading {0} ({1})" -f $f.Name, $f.Role) -ForegroundColor Cyan
            & $curl -L --fail --retry 5 --retry-delay 5 -C - -o $part $url
            if ($LASTEXITCODE -eq 0) { $ok = $true; break }
            Write-Host ("  not available from {0} (curl exit {1}); trying the next source" -f $url, $LASTEXITCODE) -ForegroundColor Yellow
        }
        if (-not $ok) { throw "Could not download $($f.Name). Run the script again to resume." }
        Move-Item -LiteralPath $part -Destination $target
    }
    $item = Get-Item -LiteralPath $target
    $manifest += [pscustomobject]@{ File = $f.Name; Role = $f.Role; GB = [math]::Round($item.Length / 1GB, 2); Folder = $f.Dir }
}
$manifest | Format-Table -AutoSize
$out = Join-Path $Root 'backend\data\test_output\video_feasibility'
New-Item -ItemType Directory -Force -Path $out | Out-Null
$manifest | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $out 'models.json') -Encoding UTF8
Write-Host 'All video models are in place. Restart ComfyUI so it sees them, then run run-video-feasibility.ps1.' -ForegroundColor Green
