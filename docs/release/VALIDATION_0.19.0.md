# CineForge AI Studio 0.19.0 — production validation record

Status: **in progress — not production-ready.** Updated 2026-11-29 (after the first Windows validation run).

## Test environment

| | |
|---|---|
| Workstation | DESKTOP-STUDIO, Windows 11 (10.0.26300), Intel Core i9-12900K (24 logical CPUs), NVIDIA RTX 3060 12 GB |
| Shell | Windows PowerShell 5.1.26100 |
| Backend env | conda `cineforge`, Python 3.12.13; onnxruntime 1.32.0, numpy 2.5.5 (requirements-optional.txt) |
| Ollama | 0.40.18 |
| Linux check runs | Claude's session VM on the same machine (same G: files), Python 3.12.16, onnxruntime 1.32.0 |
| Installed app | 0.18.2 (not yet upgraded; 0.19.0 is not built until validation passes) |

## Models

| Model | Source | Licence | Integrity |
|---|---|---|---|
| DINOv2-small (ONNX, fp32) | huggingface.co/Xenova/dinov2-small `onnx/model.onnx`, revision `560a572cedd01ab59cf1a614c2d9673397b65ef2` (converted from facebook/dinov2-small) | Apache-2.0 | SHA-256 `83141175EC78B4FF9A2BB58A4C7C264BA0054D1C2E122E5A8114B79A8D4179EA`, 88,459,888 bytes; verified against Hugging Face's X-Linked-Etag by the install script and re-checked independently |
| nomic-embed-text (v1.5) | Ollama library `nomic-embed-text:latest` | Apache-2.0 | Ollama digest `0a109f422b47`, 274 MB |
| qwen2.5vl:7b (vision reviewer) | Ollama, already installed | Apache-2.0 | digest `5ced39dfa4ba` |

Installed in `G:\...\CineForge AI Studio\ai-engine\models\embeddings` (DINOv2) and Ollama's own store; nothing on the system drive was added by CineForge.

## Defects found during validation (fixed)

| # | Found | Root cause | Fix |
|---|---|---|---|
| V-1 | Linux probe | nomic-embed-text was called without its task prefixes (model card requires `search_document:` / `search_query:`) | prefixes added per model (`bea42d2`) |
| V-2 | Linux probe | keyword search OR-ed every word, so "to"/"the" matched every passage | stopwords ignored (`bea42d2`) |
| V-3 | Windows run 1 | `image_encoder.json` written by Windows PowerShell 5.1 `Set-Content -Encoding UTF8` starts with a UTF-8 BOM (EF BB BF); the loader read `utf-8` and `json.loads` failed, so the encoder was reported unavailable | loader reads `utf-8-sig`; install script writes UTF-8 without BOM (`2e0f137`); tests for both (`4b0594e`) |
| V-4 | Linux re-run | once DINOv2 was installed, the test suite picked up the workstation's encoder and a no-encoder test failed | tests point `CINEFORGE_EMBEDDING_DIR` at an empty folder (`4b0594e`) |

## Semantic document search — Windows, real Ollama (run 1)

Temporary database; one 4-page report, one topic per page.

| Query | Expected page | Top result | Matched by | Correct |
|---|---|---|---|---|
| permit pressure check (exact words) | 3 | 3 | keyword + meaning | yes |
| burn injury to the arm (word not in the text) | 1 | 1 | meaning | yes |
| isolate the energy source before opening equipment | 4 | 4 | keyword + meaning | yes |
| what happened first, in order | 2 | 2 | meaning | yes |

Keyword-only baseline (no embedding model, Linux): 2 of 4 correct (the two meaning queries found nothing).
Results name the document and page. Query time 0.04 s. Embeddings: 768 dimensions, first call 1.5 s (model load).
**Network:** the only connections the process opened were `127.0.0.1:11434` (Ollama) and `127.0.0.1:8188` (ComfyUI
health). No external API call.

## Image encoder — load and inference

* Windows run 1: failed to load (V-3).
* Linux, same model file: loads in 0.4 s, CPUExecutionProvider, input `pixel_values` (batch, 3, H, W), output
  `last_hidden_state`; embedding = class token, 384 dimensions, finite, unit length, deterministic (test
  `test_the_installed_dinov2_model_loads_and_embeds_on_the_cpu`).
* Without onnxruntime (the installed app): status reports the encoder unavailable with the reason, and the clip
  check runs with the vision reviewer alone (test `test_encoder_files_without_onnxruntime_degrade_...`).
* Windows after the fix: **pending run 2.**

## Reviewer calibration — embedding reviewer (DINOv2), real frames and clips

Ground truth: `backend/tools/validation/labels_0190.json`, set by looking at every frame before any similarity was
computed; unchanged since. Data: installed app, projects #19–#25, read through a copy of the database.

### Clips (1 frame per second; similarity of each sample to the first frame)

| Clip | Truth | Lowest similarity |
|---|---|---|
| 470 (#21 S01-01, keeper dissolves) | problem | 0.704 |
| 491 (#22 S01-03, stranger enters) | problem | 0.775 |
| 472 (#21 S01-03, face changes) | problem | 0.833 |
| 471 (#21 S01-02, keeper leans far forward) | clean | 0.753 |
| other 11 clean clips | clean | 0.944 – 0.982 |

| Threshold (flag below) | Caught (of 3) | False alarms (of 12) |
|---|---|---|
| 0.75 (current `CLIP_SIM_MIN`) | 1 | 0 |
| 0.80 | 2 | 1 |
| **0.85** | **3** | **1** |
| 0.94 | 3 | 1 |
| 0.96 | 3 | 4 |

Recommendation: 0.85 (catches all three, one false alarm, which only asks a person to look; the encoder alone never
rejects). Small sample (3 positives): treat as provisional. **Not changed in code** pending the owner's decision
and the vision-reviewer results.

### Still frames against the character's portrait (identity)

| Frames | vs own portrait (median, range) | vs the other fisherwoman's portrait |
|---|---|---|
| same character alone (40) | 0.287 (0.151–0.668) | 0.225 (0.060–0.360) |
| extra people (8) | 0.435 | 0.294 |
| no person (4) | 0.032 | 0.048 |
| partial body (3) | 0.216 | 0.120 |

* Same character across shots (#24, 105 pairs): median 0.61 (0.34–0.89).
* Ranking works better than thresholds: 34 of 40 frames are closer to their own portrait than to the other
  character's (85%).
* Absolute thresholds do not separate identity. At the current `SIM_DIFFERENT` 0.30, 22 of 40 correct frames (55%)
  would be called a different subject; the lowest scores are wide shots with a small figure (composition, not
  identity).
* Extra people are not detectable from portrait similarity (they score higher, not lower).
* #22 keeper drawn as a woman and as a man: woman–woman 0.377, woman–man 0.558 / 0.246 — no separation.

**Finding:** whole-frame DINOv2 measures composition and scene, not who the person is. As a second reviewer for
still frames it would mark more than half of good frames "contested". Recommendation: do not rely on it for
frame-vs-portrait identity (owner decision: switch the still-frame panel off, or keep the number as information
only). A person-crop or face-identity model would be needed for identity; that is new feature work and is not
started.

## Pending (Windows run 2)

* DINOv2 load + CPU inference on Windows after V-3.
* Vision reviewer (qwen2.5vl) on the 15 clips, and agreement/disagreement with the embedding reviewer.
* Windows backend and frontend test suites.
* Then: 0.19.0 build, installed-app acceptance (new `[ACCEPTANCE]` project), installed-app checks. A clean
  standard-user Windows machine test is separate and not claimed.

## Test results so far

| Suite | Where | Result |
|---|---|---|
| Backend (36 files) | Linux VM, before V-1..V-4 | all passed |
| Backend `test_search.py`, `test_review_panel.py` after fixes | Linux VM | 6 + 10 passed (real DINOv2 test included) |
| Frontend (Vitest 24, tsc, eslint, vite build) | Linux copy | all passed, 0 new lint findings |
| Backend + frontend | Windows | pending run 2 |
