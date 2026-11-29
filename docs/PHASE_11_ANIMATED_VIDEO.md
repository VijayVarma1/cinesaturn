# Phase 11 — Animated video (owner-approved 2026-11-28)

Goal: real motion in CineForge films (moving water, walking characters, lip-synced dialogue) from local models,
behind the existing optional **Video Generation** stage. Still-image films stay the fallback (Standard Mode, or
any shot without an approved clip).

## 11.1 Feasibility test — machine result 2026-11-28: FEASIBLE (owner decision 11.2: GO, 2026-11-28)
| Item | Choice | Licence | Notes |
|---|---|---|---|
| Movement (image-to-video) | Wan2.2 TI2V-5B (`wan2.2_ti2v_5B_fp16`, ~10 GB) | Apache-2.0 | ComfyUI native; documented to fit 8 GB VRAM with offloading; 720p/24 fps native |
| Lip sync (speech-to-video) | Wan2.2 S2V-14B fp8 (`wan2.2_s2v_14B_fp8_scaled`, ~16 GB) | Apache-2.0 | ComfyUI native; 14B on 12 GB relies on offloading to the 64 GB system RAM — the main thing to measure |
| Speed-up for lip sync | lightx2v 4-step LoRA (Comfy-Org repackaged) | Apache-2.0 (lightx2v) | 4 sampling steps instead of ~20 |
| Shared | UMT5-XXL fp8 text encoder, Wan 2.1/2.2 VAEs, wav2vec2-large English audio encoder | Apache-2.0 (Wan; Facebook wav2vec2-large English models) | |

Files come from the Comfy-Org repackaged repositories on Hugging Face, into `ai-engine\models` on G: (audio encoder
into `ai-engine\ComfyUI\models\audio_encoders`). No ComfyUI, CUDA or PyTorch setting is changed.

Steps (operator, Windows):
1. `.\scripts\windows\download-video-models.ps1` (about 35 GB, resumable), then restart ComfyUI.
2. `.\scripts\windows\run-video-feasibility.ps1 -Check` (verifies nodes and files, queues nothing).
3. `.\scripts\windows\run-video-feasibility.ps1` — a ~3 s movement clip from the lighthouse film's storm shot and a
   ~5 s lip-sync clip of the keeper saying "Every night, love. Every night." (inputs copied from project #9 into
   ComfyUI's input folder). Report in `backend\data\test_output\video_feasibility\`, clips in
   `ai-engine\ComfyUI\output\cineforge_feasibility\`.

Results (RTX 3060 12 GB, 64 GB RAM, ComfyUI 0.46.0; report `feasibility_20261128-223133.json`):

| Clip | Input | Output | Time | GPU peak | Observed |
|---|---|---|---|---|---|
| Movement (TI2V-5B, 20 steps) | storm frame from #9 | 3.0 s, 1280×704, 24 fps | 10.6 min | 12,058 MiB (at the limit) | wave rolls in and bursts into spray; lighthouse and house stable and faithful to the frame; slight push-in |
| Lip sync (S2V-14B fp8 + 4-step LoRA) | keeper close-up + "Every night, love. Every night." | 4.8 s, 832×480, 16 fps, with audio | 6.4 min | 9,902 MiB | mouth opens and closes with the line, brows and head move; identity kept |

Implications for 11.3+: movement at 1280×704 uses the whole 12 GB, so production should default to a smaller size
(e.g. 832×480, upscaled at render) or fewer frames; at the measured rate a 1-minute film of ~20 shots is roughly
1.5–3.5 h of video generation (overnight batches). Lip sync is the cheaper of the two thanks to the 4-step LoRA.

Decision 11.2 (owner): go / no-go after watching both clips, with the measured minutes and GPU memory.

## 11.3–11.6 — implemented in 0.17.0 (machine-tested)
| Item | Status | Evidence |
|---|---|---|
| 11.3 Video engine connection (ComfyUI Wan2.2 TI2V-5B graph, frame as first image, motion prompt from camera move, clip assets, review) | CLOSED (automated) | `app/video/service.py`, `app/ai/providers/comfyui.py`; `tests/test_video.py` |
| 11.4 Lip sync (Wan2.2 S2V-14B + wav2vec2 + 4-step LoRA from an approved narration take) | CLOSED (automated) | `start_lipsync`; `tests/test_video.py` |
| 11.5 Timeline use with still fallback, per-clip switch, render timing, lip-sync offset in the mix, freeze QA | CLOSED (automated) | `editing/timeline.py`, `editing/ffmpeg.py`, `editing/media.py` |
| 11.5 GPU coordinator (video alone), Standard Mode refusal | CLOSED (automated) | `run_video_batch` under the GPU lock |
| 11.6 Video Studio screen, Editing Studio *Animated clip* switch | CLOSED (automated) | `frontend/src/pages/VideoStudio.tsx` + tests |
| 11.7 One animated film in the installed app | OPEN: run 4 (#22) passed machine checks but the owner rejected it | |

## 11.7 Installed-app acceptance runs (scenario `animated_film`, operator = acceptance runner)
| Run | Version | Project | Result | Found / fixed |
|---|---|---|---|---|
| 1 | 0.17.0 | #19 | 3 movement clips made, approved, in the film; QA passed; **lip sync not matched**; video stage *skipped* | Shot cast not read from the spec (`identity_refs`), stage sync skipped the video stage despite approved clips → fixed in 0.17.1 |
| 2 | 0.17.1 | #20 | All checks passed: 3 movement + 1 lip-sync clip (keeper, medium shot), video stage *completed*, QA passed, 28.4 min | Measured afterwards: the lip-synced line played at 0.5 s, its clip at 4.0 s (3.5 s apart, invisible to render QA) → fixed in 0.17.2 (mix aligns the line with its shot; mix check warns) |
| 3 | 0.17.2 | #21 | All checks passed except the new lip-sync timing check: the line now starts with its shot (14.15 s vs 14.0 s) but is 2.3 s on a 2.0 s shot | Lip-sync shots lengthened to fit their clip → fixed in 0.17.3 |
| 4 | 0.17.3 | #22 | **PASSED — all 16 checks**, 30.7 min: 3 movement + 1 lip-sync clip; line 13.15–17.54 s on its shot 13.0–18.81 s (clip 4.8 s); video stage completed; final 1080p film 56 s, QA passed | Machine checks passed, **owner REJECTED the film 2026-11-29** (see below) |

Measured on the RTX 3060 12 GB: movement clip (832×480, 81 frames, 20 steps) 3.7–5.7 min; lip-sync clip
(~2 s line, 4 steps) 3.7 min. Projects #19 and #20 are kept as evidence (not archived).

Defaults: 832×480 (16:9), 480×832 (9:16), 640×640 (1:1); movement 24 fps / 20 steps; lip sync 16 fps / 4 steps.

## Original plan 11.3–11.7
Video engine connection (storyboard frame as first frame, AI-written motion description, clip assets and a Video
Studio screen) · lip sync for dialogue shots · per-clip approval and timeline use with still fallback · GPU
coordinator (video runs alone), Standard Mode, cancellation · acceptance of one animated film in the installed app.


## Owner review of project #22 (2026-11-29): REJECTED
- Characters change from shot to shot (keeper: old woman / old man / middle-aged man; apprentice: woman / girl /
  young man). Frames are drawn from text only: the runner locks identities without reference portraits.
- 13.15–17.5 s: lip sync is good, but a male voice speaks through a woman on screen. The runner assigns voices in
  turn, not by the character's gender, and the character's gender is not fixed anywhere.
- 17.9–20.6 s: the apprentice's line plays over a still picture; only one line in the film is lip-synced.
- ~36 of 56 s are frozen (18.8–55 s): only 4 of 13 shots animated, clips are ~3.4 s and then hold, stills get
  no camera motion, and the freeze QA lets this through.
- Shot 2's movement clip invents an extra person entering from the left; it was auto-approved.
Lesson: machine checks prove the pipeline runs, not that the film is watchable; a frame review is needed before
reporting a film as done.


## Rework (owner-approved 2026-11-29): staged tests
Reviewer for portraits, frames and clips in these test projects: Claude, reviewing for the owner (authorised
2026-11-29), recorded in each decision file under `backend/data/test_output/acceptance/review/`. Owner acceptance of
the final film remains with the owner.

| Stage | Version | Project | Result |
|---|---|---|---|
| 1 one character | 0.18.0 | #23 | Stopped: production plan rejected (a 121-character role; the model was not told the limit) → 0.18.1 |
| 1 one character | 0.18.1 | #24 | Portrait chosen from 3; 26 frames. **Same woman in ~18 shots** (face, headscarf, clothes). Found: the portrait dictated the pose in every shot (hands / shell close-ups became portraits, "back to camera" faced it); an unplanned "young girl" from the screenplay was drawn as a second copy of the old woman; a hands shot not linked to her. Face-adapter tuning on 4 shots x 4 settings (`tools/face_tuning.py`, `test_output/face_tuning/sheet_tuning.jpg`): start 0.3 / weight 0.85 keeps the identity and lets the text set the shot → 0.18.2 |


## 11.8 Review that sees what the viewer sees — implemented in 0.19.0 (automated tests)
Source: a review of the open-source awesome-llm-apps collection (Apache-2.0) for patterns that address the #22
findings. Only ideas were taken; every part runs on CineForge's own local engines and nothing was copied in.

| Item | What | Where | Tests |
|---|---|---|---|
| Contact sheet + approval gate | 1 frame/s of the final render, marks per second (frozen, clip ended and holds, still in an animated film, line over a still, flagged/contested clip, film-review finding); approving a final film needs `contact_sheet_reviewed` | `app/editing/contact_sheet.py`, `final.approve_film`, `components/ContactSheet.tsx`, runner | `test_contact_sheet.py`, `ReviewAndSearch.test.tsx` |
| Clip check at 1 frame/s | samples every second (3–12 frames); the most-changed sample is the vision model's middle frame | `app/video/review.py` | `test_review_panel.py`, `test_review_gates.py` |
| Second reviewer (optional) | local ONNX image encoder on the CPU; clip: similarity of every sample to the first frame (< 0.75 = sharp change); frame vs reference: similarity next to the vision verdict; disagreement = *contested* → a person confirms | `app/ai/embeddings.py`, `app/images/drift.py`, `review.py`; `install-image-encoder.ps1` | `test_review_panel.py` (+ a real onnxruntime run with a test model) |
| Quality checks | presentation + age per character; shots are pictures (B-31); every line on a shot of its speaker; endpoint + acceptance scenarios (`expect.quality_checks`) | `app/quality/checks.py`, `/api/projects/{id}/quality-checks` | `test_quality.py` |
| Prompt tuning (proposals only) | replays past requests, scores with the checks, keeps one new rule at a time only if the score rises; never applies anything; approved rules in `config/prompt_rules.json` | `tools/prompt_tuning/tune.py`, `tune-prompts.ps1`, `app/quality/prompt_rules.py` | `test_quality.py` |
| Document search | FTS5 keyword search (BM25) + optional meaning search (Ollama `nomic-embed-text`, CPU), reciprocal rank fusion, optional re-ranking (`search_rerank`, GPU via the coordinator); migration 0013 | `app/search/service.py`, `/api/projects/{id}/search`, `components/DocumentSearch.tsx` | `test_search.py` |

Open (owner decisions or machine steps):
- Install the image encoder on the workstation (`install-image-encoder.ps1`) and calibrate the thresholds
  (`review.CLIP_SIM_MIN`, `drift.SIM_DIFFERENT` / `SIM_SAME`) on real frames from projects #22–#24; until then they
  are conservative defaults (B-33).
- Bundling onnxruntime + numpy in the desktop installer (about 40 MB, MIT/BSD): not done; the installed app uses the
  encoder only if they are added (B-35).
- `ollama pull nomic-embed-text` for meaning search (optional).
- First overnight prompt-tuning run and owner review of its proposal.
