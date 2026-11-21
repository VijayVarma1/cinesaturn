# Phase 7.1 — Test report (B-26 reference consistency)

## Automated (dev VM) — 195 passed, 0 failed
New `tests/test_references.py` (11 tests): upload needs a locked identity and a real image; replacing retires the old
reference; without references the ComfyUI graph is unchanged and nothing is uploaded; references refused with the
reason when IPAdapter is missing; reference applied (chained IPAdapterAdvanced, weight from config, upload name from
SHA-256) and frozen into the asset; a reference changed on disk fails the job; reference candidates (location framing,
no people, not listed as shots) and promoting approved shot images with crop (unapproved refused, bad crop 422);
references locked with the image stage; drift check advisory (two images by path, statuses unchanged, derived score);
derived verdict (missing answer never passes); duplicate identity refs applied once; graph builder chains adapters.
Adjusted: `test_images_gpu` fake ComfyUI answers `/object_info/*` and `/upload/image`.
Frontend: `tsc` clean, ESLint 0 errors.

## Installation check (Windows)
Files downloaded by the user: `ip-adapter-plus_sdxl_vit-h.safetensors` 847,517,512 B (191 tensors) and
`CLIP-ViT-H-14-laion2B-s32B-b79K.safetensors` 2,528,373,448 B (521 tensors); safetensors headers parsed, data ends at
file size. ComfyUI restarted; `/object_info/IPAdapterModelLoader` lists the model from `custom_nodes.ComfyUI_IPAdapter_plus`.

## Live (Windows, RTX 3060 12 GB) — project 6 "Phase 7.1 acceptance test – reference consistency (fictional product)"
Approvals inside this project by the acceptance-test operator only.
| Step | Result |
|---|---|
| Director/screenplay/identities/storyboard (qwen3:14b) | 3 concepts 56 s; plan (3 scenes) 37 s; screenplay 39 s; 6 identities (Student presentation and lamp design edited to the brief); storyboard 15 shots, **all 1024×1024 spec 1.2 (native 1:1)** |
| Text cards | 5 text-card shots excluded from SDXL automatically |
| Baseline images (no reference) | 10 in 255 s; lamp black and different in every shot |
| Reference candidates | 4 isolated lamp images (1024×1024) in ≈100 s; operator picked candidate 2 |
| Drift check v1 (self-scored) | 80–100 "consistent" while describing a different lamp → **redesigned** |
| Drift check v2 (derived) | baseline 8/8 drift (25) |
| IP-Adapter, start 0 | 8 images ≈27.5 s each after a 43 s first image (same speed as without); lamp 8/8 consistent but student removed 8/8 |
| GPU | coordinator switched text → image before the batch; card total peaked at 11,489 / 12,288 MiB (desktop included), ≈10.4 GB steady; no out-of-memory |
| Tuning | start 0.35: mean 72, scene kept 8/8 → default; start 0.25 (3 shots): mean 50 |
| Regression | projects 3 (LFI), 4 (AI Filmmaking, 66/66 approved), 5 (Phase 7) load unchanged, no references applied |

## Not tested / open
- Character and location references live (only the product was referenced live; unit-tested).
- Uploading a real product photo live (unit-tested).
- No baseline VRAM sample was taken during the no-reference batch, so the adapter's extra VRAM is not isolated.
