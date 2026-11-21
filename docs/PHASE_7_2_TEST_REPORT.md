# Phase 7.2 — Test report

## Automated (dev VM) — 213 passed, 0 failed (run in two halves: 123 + 90)
New: `tests/test_acceptance_runner.py` (10: scenario briefs valid for every workflow, title guard, stop at first gate
without the operator flag, Marketing 9:16 end to end, Creative with character + location references end to end,
disclaimer outro and refusal) and additions to `test_workflows_phase7.py` / `test_references.py` (presentation
instruction, transitions fit short shots, bounded model schemas, identity names follow the plan, card/label text fits
16:9 / 9:16 / 1:1, style-led spec 1.3 + named characters, existing storyboards keep their assembly, reference framing).
`test_projects_api` expects schema revision `0011_spec_assembly`.
Frontend unchanged in this phase (Windows build last verified at 7.1).

## Live (Windows, RTX 3060 12 GB, Ollama qwen3:14b + qwen2.5vl:7b, ComfyUI SDXL + IP-Adapter, FFmpeg 8.1, SAPI)
Approvals in projects 7–11 by the acceptance-test operator (Claude), recorded in review notes; images approved after a
contact-sheet review, speech on objective checks (duration/levels via ffprobe/volumedetect) — not listened to.

| | Corporate (7) | Education (8) | Documentaries (9) | Marketing (10) | Creative (11) |
|---|---|---|---|---|---|
| Concepts / plan / screenplay (s) | 69 / 37 / 37 | 57 / 45 / 53 | 49 / 45 / 49 | 49 / 32 / 17 | 57 / 41 / 37 |
| Storyboard | 16 shots, 82 s | 33 shots, 238 s* | 27 shots* | 9 shots, 49 s* | 16 → v2 15 shots, 90 s* |
| Images (s / per image) | 279 / 23.3 | 558 / 23.3 | 486 / 23.1 | 146 / 24.3 | 461 / 28.8 (refs); v2 395 / 26.3 |
| Frame size check | 1344×768 ✔ | 1024×1024 ✔ | 1344×768 ✔ | 768×1344 ✔ | 1344×768 ✔ |
| Text cards never painted by SDXL | ✔ | ✔ | ✔ | ✔ | (none) |
| Visual review rejections | 0 | 2 (unsafe technique) | 2 (+2 operator error, reset) | 0 | 4 reference candidates |
| Speech lines / mix LUFS | 6 / −20.5 | 13 / −20.4 | 10 / −19.8 | 2 / −20.0 | 8 / −20.4 |
| Final | 1080p 73.8 s 13.5 MB | square 95.3 s 18.9 MB | 1080p 157.5 s 23.0 MB | vertical 23.3 s 4.3 MB | 1080p 79.5 s 11.8 MB |
| Production QA | 14/14 | 13/13 | 14/14 | 13/13 | 14/14 |
| Stage sync → 100 %, video skipped | ✔ | ✔ | ✔ | ✔ | ✔ |

\* incidents: Education storyboard interrupted by a backend reload (tester-caused) and recovered; Documentaries scene 2
runaway (600 s timeout, then output cap) fixed by bounded schemas; Marketing blocked by identity naming, fixed;
Creative storyboard regenerated after the style/identity fixes.

Frame checks on the actual films: Documentaries label burned (20/60/110 s); Marketing disclaimer outro legible and
centred after fixes #6–#7 (three re-renders, each QA 13/13); Phase 7 vertical/landscape behaviour unchanged.

GPU (nvidia-smi used MiB after each step): idle 1,076–1,270; text 10,575–10,922; image 7,910–8,066 (no references),
8,852–9,064 (with references); qwen2.5vl check 7,605. No growth across runs.

Migration 0011 applied live with automatic backup `cineforge_pre_0011_spec_assembly_20261121_225621.db`; project 4
(AI Filmmaking) storyboard prompts verified identical to pre-7.2 (spec 1.1); project 5 unchanged (1.2); project 3 (LFI)
unchanged.

## Not tested / open
- Product Explainer acceptance film: full human playback (user).
- Listening review of narration in all five films.
- Python runner executed end to end on Windows (it was unit/integration-tested; live runs used the browser equivalent).
- Creative project 11's v2 storyboard predates spec pinning, so its storyboard view now shows legacy (1.1) prompts while
  its approved images keep their frozen 1.3 specs.
