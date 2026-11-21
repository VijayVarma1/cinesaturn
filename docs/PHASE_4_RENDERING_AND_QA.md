# Phase 4 — Final film rendering and production QA (v0.10.0)

## Implemented
| Capability | How |
|---|---|
| Inputs | Only the **approved** timeline + the **approved** audio mix built on that same timeline. Every image and the mix WAV are SHA-256-checked before encoding. |
| Profiles | 1080p (1920×1080), 2160p (3840×2160), vertical_1080 (1080×1920), square_1080 (1080×1080); must match the timeline format. |
| Codecs | H.264 (libx264, CRF 18) and H.265 (libx265, CRF 22, `hvc1` tag). CPU encoders: rendering never takes the GPU (NVENC deliberately unused, so no GPU-coordinator conflict). |
| Picture | Same motion/transition engine as previews; film fades; **disclosure labels burned in** while a labelled shot is on screen; optional intro/outro title cards (fades, centred text). |
| Audio | The approved mix (48 kHz), delayed by the intro card, padded/trimmed to the exact film length, AAC 192 kbps. |
| Subtitles | soft (mov_text track), burned (libass, styled), or none; shifted by the intro card. |
| Jobs | Asynchronous queue (one render at a time), progress, cancel, **retry** of failed/cancelled renders, recovery after restart, disk-space check (3× estimate) before starting, versioned file names (`film_t{timeline}_m{mix}_{profile}_{codec}_{timestamp}_{id}.mp4`). Nothing is overwritten. All file references inside FFmpeg are relative to a per-job work folder (avoids Windows path escaping); the work folder is removed afterwards. |
| Production QA | On the produced file: readable by ffprobe; dimensions; frame rate; duration (± 1.5 frames); audio present + same duration as video (sync); soft subtitle track present; **full decode of every frame**; black frames outside expected fades/cards (with timestamps); frozen picture outside static shots/cards; audio silence, clipping, loudness; speech audible where placed. Critical vs warning, recommended corrections, Markdown report (`/api/renders/{id}/qa.md`). |
| Human approval | QA never approves. "I watched it — approve final film" requires QA without critical problems, the file unchanged since QA, and acknowledgement of warnings. Stage conditions: `quality_review` ← `final_render_qa_passed`; `final_export` ← `final_film_approved` (also re-checks the file hash). |
| UI | Final film panel in Editing Studio: profile, codec, subtitles, title cards, progress/cancel/retry, QA checklist, player, MP4 + QA report download, approval. |

## Database
No migration: final renders are `render_jobs` rows (`kind='final'`), QA and approval stored in `output`.

## Tests
`tests/test_final.py` (real FFmpeg, profiles reduced to 320×180 for speed): approval gates and profile/format mismatch; full render
with title cards + soft subtitles + QA + human approval + tamper detection; burned subtitles + H.265 + retry rules; QA detects an
unintended black segment and silent audio. Full suite: **154 passed**. Frontend: tsc clean, eslint 0 errors.

## Live checks (Windows)
| Check | Result | Level |
|---|---|---|
| v0.10.0 running; `/api/render/profiles` | 4 profiles; title/label font found: `C:/Windows/Fonts/segoeui.ttf` | live |
| Final render gate on project 4 | correctly refused: timeline v2 not approved | live |
| Final render pipeline with FFmpeg 8.1 (title cards, soft + burned subtitles, H.264 + H.265, QA) | integration tests passed on the Windows workstation (user's test run, 2026-11-21) | integration (FFmpeg 4.4 + 8.1) |
| A final render of project 4's real film | needs the human approvals H-5..H-7 (takes, mix, timeline) | not yet run |
| 4K render time | not measured | not tested |

## Defects found and fixed during the phase
- Soft-subtitle input was declared after output options (FFmpeg rejects this) → inputs now precede all output options.
- QA meters were read from a `-v error` pass (meters log at info level), so audio looked silent → separate strict decode pass and meter pass.

## Known limitations
- Final render on Windows FFmpeg 8.1 (libass + drawtext with relative paths) awaits the first real approved project.
- 4K is supported but slow on CPU; no time estimate is promised.
- Title cards are plain text on black (no logo/branding layer yet).
