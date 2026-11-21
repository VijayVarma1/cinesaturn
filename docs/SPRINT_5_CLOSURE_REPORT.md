# Sprint 5 closure report — image generation (Phase 1)

Date: 2026-11-21 · Version 0.7.x · Commits 2192ad5, 3f480ed, 7f735df (+ Phase 1 closure commit)

## Verified against the live database and filesystem (read-only audit)
| Check | Result |
|---|---|
| Alembic revision | 0007_gpu_assets (backups exist before 0006 and 0007) |
| Project 4 storyboard | v1 approved, 66 shots |
| Assets | 77 = 66 approved, 10 rejected, 1 candidate |
| One approved image per shot | 66/66, no duplicates |
| Files on disk | 77/77 present, 0 orphan files, 101 MB on G: |
| SHA-256 | 77/77 match the hash recorded at generation |
| Provenance | 77/77 have frozen prompt, seed, checkpoint, sampler settings, ComfyUI prompt id |
| Rejected variants | retained (files + records); never counted as approved; `missing` regenerates shots whose only images are rejected (regression test) |
| Generation jobs | 77 storyboard_image jobs succeeded, 0 failed |
| structured_findings.py | v0.2.0, 7 public functions, untouched |

## GPU coordinator (live, RTX 3060 12 GB)
| Scenario | Evidence |
|---|---|
| Ollama → ComfyUI | qwen3:14b unloaded and confirmed by /api/ps; free VRAM back at 11,192 MiB baseline before ComfyUI loaded |
| ComfyUI → Ollama | ComfyUI freed before Qwen3 loaded; peak 11.6 GB, no overcommit |
| Measured release | 6,626 MiB returned in 2.2 s, verified against recorded baseline |
| Restart while ComfyUI owns GPU | reconcile keeps `image` (baseline persisted); ComfyUI exit clears it (test) |
| Failed release / timeout | → recovery_required, nothing acquires until Recover (tests, incl. cudaMallocAsync case) |
| Unload response not proof | test with Ollama unload returning OK while model stays loaded |
| Insufficient VRAM | measured, not assumed (test) |
Performance: first image 78 s (checkpoint from disk), then 22–27 s per 1536×640 image; peak ~9.2 GB.

## Defects found in closure
1. **Character presentation not in the image prompt (fixed in code; data decision pending).** The locked
   "Lighthouse Keeper" identity never says man/woman; its only cue ("his") lies beyond the 40-word character
   budget, so SDXL guessed. Contact sheet of all 58 approved keeper shots: consistent grey-haired man except
   **S06-06 and S07-07 (woman)**. Fix: deterministic identity check (`identity_warnings`) shown on the identity
   card and as an acknowledgement-required warning at storyboard approval. Regression tests added.
2. Stage records lag artifact approvals (project 4: screenplay stage `in_progress` although screenplay,
   storyboard and all images are approved). Backlog B-02.

## Human decisions required (not taken on the user's behalf)
- **H-1 Keeper identity:** add "man" to the locked fragment (unlock → edit → relock). This makes storyboard v1
  stale → re-plan/re-approve; then regenerate S06-06 and S07-07 (and any others the user chooses).
- **H-2 Candidate S06-06 v4:** recommendation **reject** — shows a woman, and an exterior lighthouse inside the
  interior scene.
- **H-3 Two-figure shots S03-05 and S07-01:** check against the screenplay (only one character is defined).
- **H-4 Lighthouse Exterior beam** (open since Sprint 4).

## Tests
128 backend tests pass; TypeScript and ESLint clean (1 pre-existing warning in AIDirector.tsx).
