# Image generation quality — root cause, fix and calibration (Cinesaturn 1.0.0)

_Public summary of the maintainers' calibration record. Measurements are unchanged; references to the private test project and to private evidence folders were generalised._

December 2026. Everything here was measured on the reference workstation (NVIDIA GeForce RTX 3060 12 GB, ComfyUI 0.46.0,
PyTorch 2.11.0+cu128, cudaMallocAsync) with the maintainers' calibration tool. Raw reports and images are kept in the maintainers' private records (they
show a private project).

## 1. Symptom

In a real test project, shot images got worse with every batch. All three batches used the same checkpoint, settings, prompts and
references; only the seed changed:

| Batch (studio log) | Images | Time per image | Result |
|---|---|---|---|
| v0 (first) | 52 | ~38 s | mostly usable |
| v1 | 16 | ~94 s, rising to 500 s | distorted, then noise |
| v2 | 10 | ~443 s (2 failed) | pure blue/orange noise |

The failed jobs reported `Allocation on device 0 would exceed allowed memory … Currently allocated 24.00 GiB … Device
limit 12.00 GiB`, so ComfyUI's memory had grown to twice the card.

## 2. Root cause (proven)

**ComfyUI keeps every node's output in its cache between prompts. ComfyUI_IPAdapter_plus (commit a0f451a, April 2025)
adds each reference's attention patch to the patch object of the model coming from the previous IPAdapter node
(`set_model_patch_replace` → `Attn2Replace.add`). That object is shared with the cached output of the upstream node.
When a later IPAdapter node runs again (a different reference image, weight or mask) while an upstream IPAdapter node
is served from the cache, the new patch is appended to the cached one. The character's face is the first reference of
almost every shot of that project, so its node stayed cached and the adapters of the following shots piled up from image to
image.**

Evidence:

1. *Leak experiment* (`leak` phase): the same shot, the same reference set, 10 seeds in a row. Memory stayed flat
   (torch 2464 MiB, 23.6 s per image) and every image was clean. Seed-only changes do not re-run the IPAdapter nodes, so
   nothing stacks.
2. *Replay experiment, without the fix* (`replay` phase): the studio's own requests (same
   seeds, settings and references) on a freshly freed ComfyUI, shot after shot. Memory grew by 0.8–1.6 GB with every
   new reference set: 2464 → 4064 → 4864 → 6496 → 8128 → 8928 → 9728 → 11360 → 12160 MiB. Images became distorted from
   the 5th image on (chroma noise 0.057 → 0.125) and slowed from 31 s to 70 s once memory passed the card's 12 GB. The
   replay was stopped there.
3. *Replay experiment, with the fix* : the same 40 requests. ComfyUI's memory stayed between 64 and
   2464 MiB for the whole run (22.7–41.2 s per image), every image was clean, and the v0 replays reproduced the original v0 images' measurements
   exactly (the originals were made while the cache was still clean).
4. The code path: `custom_nodes/ComfyUI_IPAdapter_plus/IPAdapterPlus.py`, `set_model_patch_replace`, and ComfyUI's
   cache reset in `main.py` (`free_memory` → `e.reset()`).

Not the cause (checked): checkpoint, VAE (the checkpoint's own), sampler/steps/CFG, resolution, precision, CLIP vision
model, reference images (sha256 verified), GPU coordination with Ollama/Maya (no other engine held the GPU during the
image batches), or dev vs packaged builds.

## 3. Fix

`backend/app/ai/providers/comfyui.py`. Before a graph whose reference (IPAdapter) part differs from the previous graph
sent to that ComfyUI, the provider resets ComfyUI's cache (`POST /free`) and waits until ComfyUI has applied it (queue
idle, card memory released, or a bounded wait; a reset that never settles fails the image instead of running it on a
stale cache). Seed-only and prompt-only changes keep the cache, which is safe as proven above. Each image records
whether a reset ran (`generation.cache_reset`) and the exact workflow sent (`generation.workflow`).

Cost: 7–17 s extra on an image whose reference set differs from the previous image (the checkpoint is reloaded from the
OS file cache). No third-party code was changed and no model was added or replaced.

## 4. Calibration suite (tests A–I, three profiles)

Isolated output folder; the test project's reference images were read only; no project,
asset or database row was written. Model `juggernaut-xl` (`juggernautXL_ragnarok.safetensors`), dpmpp_2m karras,
CFG 4.5, base 1344×768, reference weights as configured (face 0.85 from 30% of the steps, props 0.6, locations 0.35).
Times include the cache reset where the reference set changed (the first profile of every test).

| Test | References | Standard (22 steps) | GPU Production (30 steps) | High Quality (30 + 20 refine, 2016×1152) |
|---|---|---|---|---|
| A portrait | character | 26.4 s · passed | 23.4 s · passed | 38.8 s · passed |
| B full body | character + prop | 29.9 s · passed | 24.5 s · passed | 39.0 s · passed |
| C control room | location | 25.7 s · passed | 23.5 s · passed | 37.0 s · passed |
| D walkway | location + prop | 28.9 s · warning | 24.7 s · warning | 38.0 s · passed |
| E prop | prop | 25.7 s · passed | 23.5 s · passed | 36.9 s · passed |
| F combined | character + location + prop | 33.0 s · passed | 25.6 s · passed | 40.0 s · passed |
| G sunrise establishing | location | 25.7 s · passed | 23.5 s · passed | 36.8 s · passed |
| H close-up at a panel | character + prop | 29.8 s · passed | 24.6 s · passed | 38.9 s · passed |
| I character + location | character + location | 29.9 s · passed | 24.7 s · passed | 38.1 s · passed |

Peak VRAM (nvidia-smi, whole card, sampled every 0.5 s, ~1 GB of it is the Windows desktop): 10.6–11.8 GB in every
profile. There is little headroom on a 12 GB card: nothing else may use the GPU while images are generated, which the
GPU coordinator already enforces.

"warning" (D) is the technical check reacting to the dense steel-grating mesh, a real texture, not corruption: the
check asks a person to look, it does not block.

Visual assessment (by eye, on the images, not inferred from the fact that they rendered): all 27 images are coherent,
photographic and free of the noise/fragmentation seen in the v1/v2 batches. High Quality gives visibly finer
skin, hair and panel detail. Remaining weaknesses that the profiles do not fix: in A the engineer has a second pair of
glasses pushed up on her head in every profile (it comes from the reference portrait); in the close-up H and the walk
I the face is less like the reference than in A/B/F (profile and three-quarter views weaken the face adapter); in F
the vest drifts from orange towards yellow.

### Reference-weight calibration (shot F, GPU Production, one change at a time)

| Change | Effect | Decision |
|---|---|---|
| location 0.35 → 0.20 | room slightly less like the reference; person unchanged | keep 0.35 |
| location 0.35 → 0.50 | the location reference starts to appear as a picture on the wall | keep 0.35 |
| face 0.85 → 0.70 | the engineer's hair changes to a long ponytail: identity loosens | keep 0.85 |
| prop 0.60 → 0.45 | the vest turns yellow | keep 0.60 |

The configured weights are confirmed; none was raised to its maximum.

## 5. Technical validation thresholds

Measured with `app.images.integrity` on the 76 existing images of the test project and the calibration runs:

| Set | chroma_hf | edge share |
|---|---|---|
| Project batch v0 (clean) | 0.038–0.112 | 0.10–0.31 |
| Project batch v2 (noise) | 0.189–0.211 | 0.39–0.45 |
| Replay with fix (40 images) | 0.034–0.086 | 0.04–0.29 |
| Suite (31 images) | 0.024–0.071 | 0.02–0.32 |

`app.images.validation`: fail (blocks approval) at chroma_hf ≥ 0.16 or edge share ≥ 0.36, or a blank frame, or an
unreadable file; warning (a person must look) at ≥ 0.115 / ≥ 0.32. Partially distorted images (the v1 batch range,
and the first stacked images of the replay) overlap clean ones on these measurements; they are caught by the person
reviewing the image, which is why approval stays a human decision. None of the 52 approved images of the test project fails the
check, so no existing approval is affected.

## 6. Models

Only the installed checkpoint was benchmarked; nothing was downloaded. Candidates for a later, authorised evaluation:

| Model | Licence | Fits the 12 GB card with IPAdapter refs | Notes |
|---|---|---|---|
| Juggernaut XL Ragnarok (installed) | CreativeML Open RAIL++-M (SDXL), use restrictions apply | yes, as measured | selected; works with the installed SDXL IPAdapter models |
| RealVisXL V5.0 | CreativeML Open RAIL++-M | expected yes (SDXL, ~7 GB fp16) | the only SDXL alternative worth a side-by-side test; same IPAdapter models |
| FLUX.1 [schnell] | Apache 2.0 | only quantised, and SDXL IPAdapter does not apply | would need a different reference method |
| FLUX.1 [dev] | non-commercial licence | as above | not suitable for a product without a commercial licence |

## 7. How to repeat

The calibration tool reads a private project and is kept in the maintainers' records. The method above (leak, replay with and without the cache reset, profile suite, one-change-at-a-time weight calibration) can be repeated on any project with an approved storyboard; the thresholds are enforced by `app.images.validation` and covered by the automated tests.
