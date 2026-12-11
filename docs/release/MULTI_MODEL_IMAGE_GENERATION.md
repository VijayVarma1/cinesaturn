# Multi-model image generation (CineForge AI Studio 1.0.0)

December 2026. Measured on the studio PC: NVIDIA GeForce RTX 3060 12 GB, ComfyUI 0.46.0, PyTorch 2.11.0+cu128.
Raw reports and every image are in `backend/data/test_output/imagecal/` and `backend/data/test_output/live_multimodel/`
(generated files, kept out of git).

## Models

| | Juggernaut XL | RealVisXL V5.0 | Stable Diffusion XL 1.0 Base (discovery test) |
|---|---|---|---|
| File | `juggernautXL_ragnarok.safetensors` | `RealVisXL_V5.0_fp16.safetensors` | `sd_xl_base_1.0.safetensors` |
| Location | `ai-engine/models/checkpoints/` (G:) | same | same |
| Size | 7,105,350,162 B | 6,938,065,488 B | 6,938,078,334 B |
| SHA-256 | dd08fa32f98d05a2443ca1419e46df1575a0811f6e3b246d9dd47ff20f5eb66a (computed) | 6a35a7855770ae9820a3c931d4964c3817b6d9e3c6f9c4dabb5b3a94e5643b80 (matches the checksum Hugging Face publishes) | 31e35c80fc4829d14f90153f4c74cd59c90b779f6afe05a74cd6120b893f7e5b (matches Hugging Face) |
| Source | civitai.com/models/133005 (already installed) | huggingface.co/SG161222/RealVisXL_V5.0, commit ac93e0d | huggingface.co/stabilityai/stable-diffusion-xl-base-1.0, commit 4621659 |
| Licence | CreativeML Open RAIL++-M; checkpoint commercial licensing via RunDiffusion | CreativeML Open RAIL++-M (openrail++) | CreativeML Open RAIL++-M |
| Architecture | SDXL, VAE + text encoders inside (F16/F32) | SDXL, VAE + text encoders inside (F16) | SDXL, VAE + text encoders inside |
| References | SDXL IPAdapter Plus + face, CLIP-ViT-H (installed) | same models (compatible) | same |
| Settings | ai_providers.json, unchanged: dpmpp_2m karras, 30 steps, CFG 4.5 | calibrated: **dpmpp_sde karras, 30 steps, CFG 5** | generic SDXL (labelled "not calibrated"): dpmpp_2m karras, 30, CFG 5 |
| Default | yes (unchanged) | no | no |

Downloads: `scripts/windows/images/download-model.ps1` reads the SHA-256 that Hugging Face publishes for the file
(X-Linked-Etag), downloads to a `.partial` file on G:, hashes it and installs it only if it matches; it never
overwrites. Juggernaut XL was not touched.

## RealVisXL calibration (tests A portrait, F character+location+prop, G establishing)

| Config | Time per image | Result (by eye) |
|---|---|---|
| dpmpp_2m karras, 30, CFG 4.5 (Juggernaut's) | 34–42 s | good faces; vest drifts to yellow in F |
| dpmpp_2m karras, 30, CFG 6 | 26–28 s | same as above, slightly harder contrast |
| **dpmpp_sde karras, 30, CFG 5** (model card's recommendation) | 51–57 s | vest true orange as in the reference, most natural skin, no duplicated glasses — chosen |
| dpmpp_2m karras, 50, CFG 5 | 41–46 s | like CFG 4.5; vest yellow |

## Juggernaut XL vs RealVisXL (tests A–I, same prompts, references, seeds; GPU Production)

| | Juggernaut XL | RealVisXL V5.0 |
|---|---|---|
| Time per image (each image preceded by a cache reset because the reference set changes) | 33.7–43.1 s | 59.4–71.4 s |
| Peak VRAM (whole card, incl. ~1.5 GB desktop) | 10.8–11.6 GB | 11.2–11.6 GB |
| Technical check | 8 passed, 1 warning (D steel grating, as before) | 9 passed |
| High Quality profile (F, 2016×1152) | 40 s (earlier suite) | 157 s |

Both sets are in `model_compare_AI.jpg`. CineForge does not rank the models; the filmmaker chooses per shot.
Observed by eye: RealVisXL keeps the vest's orange and gives softer, more natural skin; Juggernaut XL is crisper and
more contrasty and about 1.8× faster.

## Switching, memory and handover

* Alternating models shot after shot (8 images, with references): every switch unloaded the previous checkpoint
  first (`cache_reset.reason = "model switch"`, ~1.1 s wait); ComfyUI's memory stayed flat (torch 832–2464 MiB,
  card 8.9–9.4 GB after each image); no stacking, every image clean. After the run `/free` returned the card to
  1.57 GB.
* The reference-cache fix is unchanged; the model-switch unload is an additional condition.
* Handover with the studio's GPU coordinator: RealVisXL image (card 8.99 GB) → Ollama owner in 2.2 s (1.60 GB) →
  Ollama model loaded (8.89 GB) → voice-engine owner in 2.8 s (1.60 GB free for the voice engine) → image owner
  again → Juggernaut XL image (8.98 GB) → released (1.56 GB). The Maya voice worker itself was not started in this
  test; the measured hand-over leaves the card free for it.

## Live acceptance through the API (isolated studio, real ComfyUI)

`tools/live_multimodel.py` (run / verify / discover), in `live_multimodel/run_20261211_142518`:

1. Discovery found both models as *Available*; *Validate* ran real test images: Juggernaut 14.2 s + 18.3 s with a
   reference, RealVisXL 25.4 s + 31.5 s; both *Ready*; RealVisXL's checksum matches.
2. Four shots set to Juggernaut / RealVisXL / Juggernaut / RealVisXL; one generate call made them grouped by model
   (one switch); each image records its model, settings and checksum; all passed the technical check.
3. Shot S01-01: Juggernaut v0 rejected → regenerated with RealVisXL (v1) → regenerated back with Juggernaut (v2).
   History: v0 Juggernaut rejected, v1 RealVisXL, v2 Juggernaut; each version records its source, the model change
   and why the sampling settings were not transferred. v1 approved; the approval holds its file's SHA-256.
4. A new process on the same studio ("restart"): both models still *Ready*, every shot's model selection and the
   history unchanged.
5. Future-model discovery: SDXL 1.0 Base (not in the catalogue) moved into `checkpoints` → rescan found it
   (name from the file's own metadata, generic settings labelled not calibrated), *Validate* passed, it was selected
   for a shot and generated an image (30.4 s, technical passed). No code change.

## Limitations

* RealVisXL with the calibrated sampler is about twice as slow as Juggernaut; its High Quality pass is 2.6 min.
* Only SDXL checkpoints are supported; SD 1.x, SD3, FLUX and UNet-only files are shown as unsupported/incompatible.
* Model load time cannot be separated from the cache reset in normal use (every reference change already reloads):
  same-reference consecutive images take ~24 s (Juggernaut) vs ~34 s after a reset.
* Validation proves the model loads and produces sound images with a reference; it does not judge cinematic quality.
* SDXL 1.0 Base stays in the checkpoints folder as a third model; move it out to hide it.
