# Phase 7 — Test report

## Automated (dev VM, Python 3.12) — 184 passed, 0 failed
(run in two halves: 131 + 53; the previous 172 plus 12 new)

New `tests/test_workflows_phase7.py`:
| Test | Covers |
|---|---|
| new_workflows_are_complete_configurations… (×6) | each new workflow active, only shared catalogue stages, optional video, director constraints, aspect field, screenplay/audio/render/validation config reach the prompts, no LFI plan hook |
| existing_workflows_unchanged_except_optional_video | AI Filmmaking and LFI configuration unchanged; 8 workflows |
| optional_stage_can_be_skipped_but_required_cannot | 409 for a required stage; 409 while earlier stages are unfinished; `optional` in the stages API |
| native_vertical_and_square_specs_landscape_untouched | 768×1344 / 1024×1024 with guidance, spec 1.2; 16:9 spec unchanged |
| workflow_requires_subtitles_for_final_render | 422 for `subtitles: none` in Marketing |
| product_explainer_vertical_through_the_shared_pipeline | brief → concepts → plan → screenplay → identities → storyboard (9:16 in every shot prompt, 768×1344 spec 1.2) → images (native size) → text cards never sent to ComfyUI, rendered as candidates → timeline format from the brief, `fill`, no crop warning → stage sync skips video |
| card_text_and_native_render | quoted-text extraction incl. apostrophes; cards at 9:16, 1:1, 2.39:1 |

Existing tests adjusted (reason recorded): `test_projects_api` and `test_workflow_registry` inject a planned workflow
instead of relying on Product Explainer being planned; `test_production` expects `video_generation` → `skipped`;
`test_images_gpu` fake ComfyUI can return the requested size; `test_storyboard` fake model accepts a plan override.
Frontend: `tsc` clean, ESLint 0 errors (1 pre-existing warning). Vite production build: to be run on Windows.

## Live — Product Explainer end to end (Windows, RTX 3060 12 GB, real database), 2026-11-21
Project 5 *"Phase 7 acceptance test – Product Explainer (fictional product)"*, fictional "Lumora Desk Lamp", 30 s,
**9:16**. All approvals inside this project were given by the acceptance-test operator (the assistant) and are
recorded as such in review notes; no other project was touched.

| Step | Engine | Result |
|---|---|---|
| Health | Ollama 0.40.16, ComfyUI 0.46.0, FFmpeg 8.1 | all online; backend reported 8 workflows |
| Concepts | qwen3:14b | 3 concepts, 67.5 s (load 11.8 s) |
| Plan v1 | qwen3:14b | 10 scenes / 30 s, 58.9 s — regenerated with direction "exactly 4 scenes" |
| Plan v2 | qwen3:14b | 4 scenes / 30 s, 40.2 s; 1 warning (lamp named in scenes without a character profile) acknowledged |
| Screenplay | qwen3:14b | 4 scenes in ≈42 s, narration + on-screen CTA; 4 duration warnings (est. 60 s vs 30 s) acknowledged |
| Identities | qwen3:14b | 6 proposed; Student warned "presentation not stated" → edited to "young woman" (script uses "her"); all locked |
| Storyboard | qwen3:14b | 16 shots in 131 s; **all 768×1344, spec 1.2, vertical guidance in every prompt**; 2 coverage warnings acknowledged |
| GPU hand-over | coordinator | Ollama unloaded (no models loaded) before ComfyUI ran; state `image` |
| Images | ComfyUI SDXL | 16/16 in 441 s (≈27.6 s/image after load), **all native 768×1344** |
| Visual review | operator | character consistent; compositions vertical-native; **defect: 3 of 5 text-card images unreadable, 2 without text** → text-card renderer built, 5 cards rendered (legible, exact words), 5 SDXL text-card images rejected, 16 approved |
| Timeline | editing engine | format **9:16 from the brief**, framing `fill`, 16 clips, 52.5 s, 0 errors, 0 warnings (no crop) |
| Speech | Windows SAPI (Zira) | 6/6 takes in < 21 s; 48 kHz, mean ≈ −21 dB, peaks −2…−5 dB. Approved on objective checks — **not listened to** |
| Mix | FFmpeg | 0.8 s; QA 5/5: 52.5 s, peak −5.2 dBFS, −20.3 LUFS, speech in every line |
| Final render | FFmpeg 8.1 | profile auto → `vertical_1080`; 1080×1920 H.264 + AAC + soft subtitles, 52.5 s, 8.59 MB, < 30 s; **production QA 14/14 passed** |
| Frame check | operator | 8 frames extracted: full-frame vertical, cards legible, CTA last |
| Stage sync | production | all stages done, `video_generation` → **skipped**, progress 100 % |
| Regression | — | project 4 (AI Filmmaking): 66/66 approved, spec 1.1, 1536×640 unchanged; project 3 (LFI) 100 % unchanged |

## Not tested
- Corporate, Education, Documentaries, Marketing, Creative Storytelling were not run live (unit/integration only).
- Square 1:1 live generation (unit-tested only).
- Listening review of narration; full playback of the final film by a human.
- Vite production build (Windows step for the user).
