# CineForge — completion backlog

Updated 2026-11-21 (after Phase 3). Done items stay listed for traceability.

## Engineering backlog
| ID | Item | Status |
|---|---|---|
| B-01 | FFmpeg backend, discovery, health | ✅ Phase 2 |
| B-02 | Stage sync (human-triggered) | ✅ Phase 5 |
| B-03..B-06 | Timelines, validation, Editing Studio, preview renders | ✅ Phase 2 |
| B-07 | Audio engine | ✅ Phase 3 |
| B-08 | Final renderer | ✅ Phase 4 |
| B-09 | Production QA report | ✅ Phase 4 |
| B-20 | First real final render on Windows FFmpeg 8.1 (after H-5..H-7) | open |
| B-21 | Branding layer for title cards (logo) | open |
| B-10 | Workflow expansion + Product Explainer end-to-end | ✅ Phase 7 |
| B-11 | LFI evidence chain on structured_findings v0.2.0 | ✅ Phase 6 |
| B-12 | Packaging (Tauri / portable), clean-machine test | Phase 9 |
| B-14 | Real storage card | ✅ Phase 5 |
| B-22 | Single-project restore from an export package | open |
| B-23 | Local OCR for scanned investigation pages (e.g. Tesseract, IT approval) | open |
| B-24 | Multi-user reviewer identity and sign-off for LFI approvals | Phase 8/9 |
| B-25 | Live LFI run with a real report and the local model (AI evidence + narrative) | open |
| B-15 | `video_generation` optional per workflow (engine still open) | ✅ Phase 7 (optional) |
| B-16 | Native 9:16 / 1:1 image generation per format | ✅ Phase 7 |
| B-26 | Product/prop appearance consistency (reference image / IP-adapter via ComfyUI) | ✅ Phase 7.1 |
| B-29 | Masked (subject-only) IP-Adapter conditioning; per-identity weight/start overrides | open |
| B-30 | Redistribution review of GPL-3.0 ComfyUI_IPAdapter_plus before any installer | Phase 9 |
| B-27 | Image-to-video provider for the optional `video_generation` stage | open |
| B-28 | Live runs of the other five new workflows and of a 1:1 project | ✅ Phase 7.2 |
| B-31 | Storyboard validation: flag shot descriptions that are transitions/effects ('screen fades to black'), not pictures | ✅ 0.19.0 (Phase 11.8) |
| B-32 | Voice choice from identity presentation (voice gender/age metadata) | open |
| B-33 | Drift check calibration for stylised art and small subjects (or a stronger local vision model) | partly: independent image-encoder reviewer in 0.19.0; thresholds to calibrate on real frames |
| B-34 | ✅ QA check for text legibility/overflow on cards and labels (Phase 8 H-04, "text fits the frame") | done |
| B-35 | Bundle onnxruntime + numpy in the desktop installer so the installed app can use the image encoder (size, licence notices) | open |
| B-36 | Contact sheet, clip check at 1 frame/s, document search, quality checks, prompt tuning (Phase 11.8) | ✅ 0.19.0 |
| B-17 | Piper voices installation (user/IT); Kokoro provider via GPU coordinator | open |
| B-18 | Local subtitle translation via Ollama | open |
| B-19 | Drag-and-drop waveform lanes for the mix | open (Phase 8 UX) |

## Human approval gates (never taken by the assistant)
| ID | Decision | Consequence |
|---|---|---|
| H-1 | Add "man" to the locked Lighthouse Keeper identity | Storyboard becomes stale → re-approve; regenerate S06-06, S07-07 |
| H-2 | Candidate S06-06 v4 | Recommendation: reject (woman; exterior lighthouse inside) |
| H-3 | Two-figure shots S03-05, S07-01 | Check against screenplay |
| H-4 | Lighthouse Exterior beam | Open since Sprint 4 |
| H-5 | Voices per speaker + approval of the 25 speech takes (project 4) | Needed before the mix can render live |
| H-6 | Mix approval after listening | Completes the audio stage |
| H-7 | Timeline approval (project 4, v2 draft) | Completes the editing stage |
| H-8 | Final film approval after watching | Completes final export |
| H-10 | Legacy LFI project 3: upload its report to start the new evidence workflow (its old stage records are kept as they are) | Optional |
| H-9 | Click 'Bring stages up to date' for project 4 (stages 3–6 are ready) | Marks those stages done |
