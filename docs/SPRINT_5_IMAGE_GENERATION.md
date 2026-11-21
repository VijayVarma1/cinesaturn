# Sprint 5 — Image Generation Engine & GPU coordination (v0.7.0)

## GPU coordinator (`app/ai/gpu.py`, table `gpu_state`)
States: `idle → text | image → releasing → idle`, plus `recovery_required`.
- **Stored state is a hint only.** On startup and on every acquire, ownership is derived from live readings:
  Ollama `/api/ps` (loaded models), ComfyUI `/queue` + `/system_stats` `torch_vram_total` (memory held by its
  process), and nvidia-smi.
- **An unload/free response is not proof.** ComfyUI's `POST /free` only sets a flag; Ollama's unload returns at once.
  A release is confirmed only when the engine itself reports holding nothing (Ollama: no loaded models; ComfyUI:
  empty queue and < 512 MiB held), polled for up to 45 s.
- **Free VRAM is measured, never assumed.** Before an image job, ComfyUI's reported free VRAM must cover the
  checkpoint (7 GB) + 1 GB margin; other apps' usage is accounted for automatically.
- `recovery_required` on: release timeout, both engines holding memory, insufficient VRAM. Nothing acquires the GPU
  until Settings → **Recover GPU** confirms a clean reading.
- Text jobs now acquire the GPU for Ollama through the coordinator (frees ComfyUI first if it holds memory).

## Image engine (`app/images/service.py`)
- Input: approved, current storyboard → provider-independent image specs (v1.1). ComfyUI is the first executor.
- ComfyUI graph = the manually verified workflow (checkpoint, 2× CLIP encode, empty latent, KSampler, VAE decode,
  save). Settings: 30 steps, CFG 4.5, dpmpp_2m / karras (in `config/ai_providers.json`; tune after live review).
- Each image = generation job + **Asset** with the **frozen spec** and generation settings (checkpoint, sampler,
  seed, ComfyUI prompt id, duration). Later changes to prompt assembly never alter an existing image's record.
- Files: `backend/data/assets/project_<id>/storyboard_<id>/<shot_id>_vNN.png` (G: drive), SHA-256 recorded.
- Variants: deterministic seeds derived from the shot seed; up to 5 per shot.
- Review: approve (one per shot) / reject / reset. Stage gate `images_approved`: every shot needs an approved image.

## API
`GET /api/projects/{id}/images` · `POST …/images/generate {mode: missing|selected, shot_ids}` ·
`POST /api/assets/{id}/approve|reject|reset` · `GET /api/assets/{id}/file` ·
`GET /api/ai/gpu` · `POST /api/ai/gpu/reconcile|release|recover`

## Frontend
Image Studio (sidebar): ComfyUI + GPU status, generate missing / new variants for selected shots, variant review with
approve/reject, enlarge. Settings: GPU owner panel with Recover; "Free GPU memory" now releases through the coordinator.

## Tests: 123 (was 111)
Ownership from live readings; both-engines → recovery; unload response not trusted; ComfyUI free verified;
insufficient measured VRAM; end-to-end generation with frozen spec and files; variants; review + stage gate;
text-after-image frees ComfyUI; ComfyUI execution error isolated to one shot.

## Live verification (2026-11-21, RTX 3060 12 GB, ComfyUI 0.46.0, Juggernaut XL)
- 5 storyboard shots generated at 1536x640 (project 4, scene 1). First image 78 s (checkpoint read from disk);
  subsequent images 23-27 s. Peak card usage ~9.2 GB.
- **Bug found and fixed (Sprint 5.1):** this ComfyUI uses the `cudaMallocAsync` allocator, so `/system_stats`
  `torch_vram_total` reports ~32 MiB while the 7 GB checkpoint is loaded. The coordinator trusted that figure,
  never sent `/free`, and reported "released" while 6.8 GB was still held.
  Fix: ComfyUI ownership is now recorded with a *baseline* (measured free VRAM just before ComfyUI loads), and a
  release counts only when measured free VRAM returns to that baseline (+-1 GiB). Without a baseline (ComfyUI used
  from its own UI), text jobs still send `/free` and wait for free VRAM to settle. Regression tests added.
- Verified after the fix:
  - image -> release: 6,626 MiB returned in 2.2 s, measured; card back to ~2.2 GB.
  - reconcile while ComfyUI holds memory -> `image` (ownership survives restart).
  - text (qwen3:14b loaded, 11.6 GB used) -> image: Ollama unloaded and confirmed; free VRAM back at the
    11,192 MiB baseline before ComfyUI loaded.
  - image -> text: ComfyUI freed before Qwen3 loaded (11.6 GB total, no overcommit).
- Tests: 123.

## Sprint 5.2 - Asset Library
The sidebar "Asset Library" link was a leftover inert placeholder from the original UI shell; it is now a real page.
- `GET /api/assets?project_id&status&search&kind&limit&offset` - all assets, newest first, with per-status counts.
- `GET /api/assets/{id}?verify=true` - frozen spec, generation settings, file location/size, and an on-demand
  SHA-256 integrity check against the hash recorded at generation.
- Page: filter by project / status / shot ID, thumbnails, detail panel (preview, seed, checkpoint, settings, render
  time, review note, timestamps, path, hash, frozen prompt). Review decisions stay in Image Studio.
- Live (project 4): 77 assets = 66 approved (one per shot, 66/66), 10 rejected, 1 unreviewed candidate;
  all 77 files verified against their recorded SHA-256. Tests: 124.
