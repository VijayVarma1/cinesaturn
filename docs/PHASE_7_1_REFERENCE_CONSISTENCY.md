# Phase 7.1 — Reference-image consistency (B-26) · v0.13.1

## Problem
Text prompts cannot hold a product or person constant across SDXL shots. Phase 7 live run: the locked lamp
identity said "chrome and white", every frame showed a different black task lamp.

## What was installed (with the user's approval, 2026-11-21)
| Item | Source | Licence | Location |
|---|---|---|---|
| ComfyUI_IPAdapter_plus custom node, commit `a0f451a` (2025-04-14, maintenance-only) | github.com/cubiq/ComfyUI_IPAdapter_plus | GPL-3.0 | `ai-engine/ComfyUI/custom_nodes/` |
| `ip-adapter-plus_sdxl_vit-h.safetensors` | huggingface.co/h94/IP-Adapter (sdxl_models) | Apache-2.0 | `ai-engine/models/ipadapter/` |
| `CLIP-ViT-H-14-laion2B-s32B-b79K.safetensors` (renamed `models/image_encoder/model.safetensors`) | huggingface.co/h94/IP-Adapter | see model card | `ai-engine/models/clip_vision/` |

No new Python packages (the node needs `einops`, already a ComfyUI dependency). No CUDA / PyTorch / ComfyUI
upgrade. `extra_model_paths.yaml` gained `clip_vision:` and `ipadapter:` entries. Models were downloaded by the user
(Hugging Face is not reachable from the assistant's shells). **Licensing:** the GPL-3.0 node is fine for local internal
use; it must be reviewed before CineForge is redistributed as an installer (Phase 9).

## Design
- **References are a person's decision.** A locked identity gets one reference image by: uploading a real photo,
  promoting an *approved* shot image (optional crop), or generating clean candidates of the identity alone
  (product on plain background / character full figure / empty location) and picking one. The stored reference is an
  `Asset(kind="reference")` with its origin, source asset and SHA-256; replacing or removing retires the old one.
  Uses the existing `visual_identities.reference_asset_ids` column — **no migration**.
- **Frozen into every image.** At job time each shot resolves the references of the identities it shows (deduplicated,
  strongest first, max 2; weights per kind in `config/ai_providers.json` → `juggernaut-xl.default_options.reference`:
  prop 0.6, character 0.5, location 0.35; **start_at 0.35**, see tuning below). They are stored in the image's spec (asset id + SHA-256). The file is
  re-hashed before use; a changed file fails the job instead of being used silently.
- **Executor.** ComfyUI uploads each reference (`/upload/image`, subfolder `cineforge_refs`) and chains
  `IPAdapterAdvanced` nodes (IPAdapterModelLoader + CLIPVisionLoader) between the checkpoint and the sampler.
  **A shot without references produces exactly the previous graph** — AI Filmmaking, LFI and all approved images are
  unaffected. If references exist but the nodes/models are missing, generation is refused with the reason (never
  silently generated without them).
- **Drift check (advisory).** "Check consistency" in Image Studio compares each shot with the reference of every
  identity it shows using the local vision model (`image_understanding`, qwen2.5vl:7b) under the GPU coordinator.
  The model lists differences first, then answers yes/no for colours, shape, details and same subject; the verdict
  and 0–100 score are **derived** from those answers. Results never approve, reject or regenerate anything.
- Vision jobs now accept images by path + SHA-256 (verified and downscaled when the job runs; the job record stores
  no image data).

## UI
Storyboard Studio → each locked identity: reference thumbnail, *Upload reference*, *Generate candidates*,
*Use as reference*, *Remove reference*. Image Studio: *Check consistency*, per-image reference used and
consistency verdict with differences.

## Live findings that changed the design
1. qwen2.5vl's self-reported 0–100 score was 80–100 while it described a different lamp → derived verdict.
2. A shot can list the same identity twice (character and prop) → references and checks deduplicated
   (otherwise the reference would have been applied twice).
3. Applied from the first sampling step (start_at 0), IP-Adapter Plus copied the reference's whole composition: every
   shot became a lamp product photo and the student disappeared (8/8). Starting at 35 % of the steps lets the text
   prompt set the layout and the reference set the product's appearance → new default `start_at: 0.35`.

## Tuning result (live, project 6, 1:1, 8 lamp shots, derived consistency score)
| Variant | Score per shot | Mean | Consistent | Scene kept |
|---|---|---|---|---|
| A — no reference | 25 ×8 | 25 | 0/8 | 8/8 |
| B — weight 0.6, start 0 | 100 ×8 | 100 | 8/8 | **0/8** |
| **C — weight 0.6, start 0.35 (default)** | 100, 25, 100, 75, 25, 75, 75, 100 | **72** | 3/8 (6/8 ≥ 75) | **8/8** |
| D — weight 0.6, start 0.25 (3 shots) | 25, 25, 100 | 50 | 1/3 | 3/3 |

Each variant also has its own seed, so seed and setting are confounded and the sample is small: the numbers show the
direction, not a precise optimum. The two C shots still scored 25 show a dark lamp; the drift check flags exactly those
for a new variant or rejection.

## Known limits / next steps
- Without a mask the adapter conditions the whole frame; per-region attention masks (subject only) would give
  stronger product fidelity without composition transfer → backlog B-29.
- Weights and start/end are global per image model (config); per-identity or per-shot overrides → B-29.
- qwen2.5vl returned an empty `differences` list in this run while answering the yes/no checks; the verdict does not
  depend on it.

## Setting up another machine
Clone the node into `ai-engine/ComfyUI/custom_nodes/`, place the two model files in `ai-engine/models/ipadapter` and
`ai-engine/models/clip_vision`, add `clip_vision: clip_vision/` and `ipadapter: ipadapter/` to the `cineforge:` block
of `ai-engine/ComfyUI/extra_model_paths.yaml`, restart ComfyUI. (`ai-engine/` is not in git.)
