# Voice Studio — test strategy

Rule: a feature is reported as working only when a test exercised it. Real-inference claims come only from real
runs on the workstation (never mocks). Unit tests use a fake engine and say so in their names.

## Levels
| Level | Where | What |
|---|---|---|
| Backend unit / API | Linux VM + Windows (`pytest`) | consent gate (no consent → 403 for prepare/generate; revoked → blocked; language outside scope → blocked), profile CRUD + versions, upload validation (too short, silent, clipped, wrong format, corrupt, too large), originals untouched, path traversal refused, export only to an existing user folder, delete needs typed confirmation and leaves other profiles/projects untouched, segmentation (EN/HI/GU punctuation incl. `।`), stitching order + silence, segment regeneration, script detection, routing (unsupported language refused, no fallback unless allowed), GPU coordinator `voice` owner (acquire/release with simulated readings), backup includes the voice folder, migration 0014 upgrade on a copy of a real DB |
| Worker contract | Linux VM | `worker.py` with the `fake` engine: health, capabilities, prepare, generate, unload, token check, 127.0.0.1 only |
| Frontend | Vitest | every screen renders loading / empty / error / ready; consent step blocks the clone flow; recorder states; segment list regenerate; language labels show measured status |
| Real inference | Windows workstation (RTX 3060) | benchmark (`run-voice-benchmark.ps1`): Maya 2 Native and Qwen3-TTS on the same references; EN, HI, GU, EN/HI and EN/GU code-switching, numbers, long text; RTF, load time, peak VRAM, CPU mode; scored by Whisper CER, Whisper language ID, ECAPA similarity, clipping/silence |
| End-to-end | Windows, live backend | profile → consent → upload → reference → Text-to-Voice (EN/HI/GU) → library → export WAV/MP3 to a chosen folder; project speaker mapped to a profile → speech take in Audio Studio → timeline; GPU handover voice ↔ Ollama ↔ ComfyUI with measured release; offline (HF_HUB_OFFLINE, no network calls) |
| Human listening | owner | the only acceptance of naturalness, identity and pronunciation; recorded as NOT TESTED until the owner listens |

## Acceptance evidence
Runs write their evidence (never committed) under `backend/data/test_output/voice/`: probe.json, step logs, `bench/`
(references, WAVs, results.json, scores.json, summary.json). Summaries go into `MODEL_EVALUATION.md` and
`docs/release/ACCEPTANCE_REPORT.md`.
