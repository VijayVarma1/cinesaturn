# Voice Studio 0.20.0 — acceptance record

Workstation: RTX 3060 12 GB (driver 610.88), i9-12900K, 64 GB, Windows 11 Pro 10.0.26300, PowerShell 5.1.
Evidence (kept, not committed): `backend/data/test_output/voice/` — `probe.json`, `bench/` (audio, results.json,
scores.json, summary.json, logs), `acceptance/acceptance.json` + `acceptance.log`, `acceptance_run1/`,
`windows_tests_*.log`, listening pack `acceptance/listening/`.

Real-inference runs use licensed **synthetic** reference voices (Maya 2 Native built-ins); no real person's voice was
used. Statuses: PASS / FAIL / PARTIAL / NOT TESTED.

| Requirement | Status | Evidence |
|---|---|---|
| ≥ 3 independent profiles | PASS | acceptance: 4 profiles (3 with consent, 1 without) |
| Consent blocks unauthorised cloning | PASS | upload 201, prepare 403, generate 403; unit tests incl. revocation and language scope |
| Quick cloning end-to-end | PASS | EN/HI/GU: consent → recording checks → reference → generation (API, real engine) |
| Guided trainer | PARTIAL | scripts, upload of trainer takes, coverage: tested; UI recorder tested with mocks; **real microphone recording on the workstation not done** |
| English real generation | PASS | benchmark CER 0.00 (13 clips); acceptance |
| Hindi real generation | PASS | benchmark CER 0.02–0.08; acceptance |
| Gujarati real generation | PARTIAL | real Gujarati speech on short lines (CER 0.06–0.08, recognised as Gujarati); long text/mixed need a Gujarati listener → *experimental* |
| Voice identity — human listening | NOT TESTED | listening pack prepared for the owner |
| Cross-language | PASS (documented) | identity scores 0.76–0.86 vs 0.44–0.55 between speakers; limitations in MODEL_EVALUATION |
| Long scripts, no missing/duplicated segments | PASS | 3-paragraph script: 12 segments in order, text fully covered, 128.8 s (twice, identical) |
| Segment regeneration | PASS | new take of one segment, others unchanged, new stitched take, old kept |
| WAV and MP3 export | PASS | both written |
| User-selected destination | PASS | `<projects folder>\CineForge-voice-exports` (outside CineForge); program folder and relative paths refused (tests) |
| Existing GPU coordinator used | PASS | owner *voice*; measured handovers voice→Ollama, Ollama→voice, voice↔ComfyUI (coordinator-level, no image job) |
| CPU mode | PASS (limitation reported) | Maya refuses CPU with a clear message; Qwen CPU measured (RTF 6.6–6.8) |
| Offline | PASS | backend process: zero non-local connection attempts; worker runs with HF_HUB_OFFLINE=1 on 127.0.0.1 |
| Backup includes profiles and assets | PASS | studio backup verified (60 files, 19 voice files); voice folder on another drive included (unit test) |
| Restore | PARTIAL | profile package export→restore tested; studio-backup **restore** of voice data not exercised |
| All eight workflows | PASS (asset level) | generated audio saved into a project of each of the 8 workflows and listed in its Audio Studio |
| Audio Studio | PASS | project speaker → studio voice via speech engine (real Maya); outdated-voice flag (unit) |
| Editing Studio timeline | PARTIAL | voice assets are ordinary project audio assets accepted by the mix; placement + final render with a voice asset not run |
| Privacy — no automatic upload | PASS | offline check; no code path sends audio |
| Restart | PASS | profiles + library intact after a new app lifespan |
| Migration 0014 | PASS | copies of the dev DB (0011) and the installed app's DB (0012) upgraded with automatic backup; row counts equal; integrity ok |
| Backend tests | PASS | Linux 334 passed / 1 skipped; **Windows (PS 5.1, conda cineforge, FFmpeg 8.1) 334 passed / 1 skipped** |
| Frontend tests | PASS | Vitest 31 passed (Linux and Windows); tsc, eslint (0 errors), vite build |
| Standard user / no admin | PARTIAL | nothing needs elevation; a clean standard-user machine was **not** tested |

## 0.20.0 release hardening (2026-12-09)

Evidence (kept, not committed) in `backend/data/test_output/voice/`: `release/film|backup|gpu|packaged|portable/`
(`*.json`, logs, `gpu_log.json`, `gpu_test_image.png`, `voice_acceptance_film.mp4`), `human_acceptance_package/`,
`windows_tests_*.log`. Tools: `backend/tools/voice_release_acceptance.py`, `voice_packaged_check.py`,
`voice_listening_pack.py`; launchers `scripts/windows/voice/run-release-acceptance.ps1`, `test-packaged-voice.ps1`.
Every run used its own throw-away database and data folder; no existing project, film, recording, database or backup
was opened for writing.

### Final matrix
| Area | Item | Status | Evidence / note |
|---|---|---|---|
| Human acceptance | Package (index, 16 samples, texts, language, profile, reference, engine revision, settings, what to listen for, FEEDBACK.csv, LANGUAGE_DECISIONS.md) | PASS | `human_acceptance_package/README.md` |
| | English — human listening | NOT TESTED | engine status *supported*; human validation pending |
| | Hindi — human listening | NOT TESTED | engine status *supported*; human validation pending |
| | Gujarati — human listening | NOT TESTED | stays **experimental** until a Gujarati-speaking listener validates naturalness, pronunciation and long-form output |
| | Generated voices marked human-approved automatically | PASS (never) | no code path sets approval; documented in PRIVACY_AND_CONSENT |
| Guided trainer | Microphone enumeration, permission refused, no device, device busy, record, pause/resume, stop, playback, re-record, use take, upload-failure recovery | PASS (automated, stubbed browser media) | `Recorder.test.tsx` (3 tests); fixes in commit 2337588 |
| | Transcript correction, reference preparation from trainer takes | PASS (API + UI unit) | trainer button + reference endpoint tests |
| | **Real microphone hardware** on the workstation (WebView2 permission prompt, real device, real takes) | NOT TESTED | needs the owner at the microphone |
| Filmmaking | Speakers → studio voices; speech takes in real Maya voices (6/6 lines) | PASS | `release/film.json` |
| | Narration and dialogue tracks; positioning (scene order, no overlap) | PASS | 6 clips, no validation errors |
| | Timeline lengthened for real speech (new timeline version) | PASS | 120.0 s → 156.7 s for 133.1 s of speech; found by this test (first run failed: last line after film end) |
| | Segment replacement (one line re-voiced) | PASS | take 12 → 17 |
| | Voice Studio library audio on the narration track | PASS | |
| | Mix render + approval; final film render; audio integrity | PASS | mix 156.69 s, film 158.75 s, mean volume −27.6 dB, QA errors none |
| | Timeline and mix persist after restart | PASS | |
| | Story and storyboard images in this run | note | test fixtures (deterministic text/images); real ComfyUI is covered by the GPU run below |
| Backup/restore | Full studio backup with voice folder on another folder | PASS | 20 files, verified |
| | Restore into an isolated environment (own database and voice folder) | PASS | schema 0014, app 0.20.0 |
| | Profiles, recordings, references, generated audio, consent records, project asset — hashes | PASS | 3 profiles, 3 recordings, 3 references, 1 generated, 1 asset, 0 mismatches, 3 consents |
| | Restored profile usable (real Gujarati generation) | PASS | |
| | Existing database / working backup untouched | PASS | restore targeted `release/backup/restored` only |
| GPU (RTX 3060 12 GB) | Maya voice 1 | PASS | 2031 → 9712 MiB |
| | Release voice, VRAM measured | PASS | 9712 → 2060 MiB, owner idle |
| | Load ComfyUI, real SDXL image (Juggernaut XL, 832×480, 20 steps) | PASS | 63 s, 8952 MiB, `gpu_test_image.png` |
| | Release ComfyUI | PASS | 8952 → 2307 MiB, owner idle |
| | Maya again, second segment | PASS | 49.5 s incl. engine start, 9861 MiB |
| | Ollama handover voice → text → voice | PASS | qwen3:14b loaded only while text owned the GPU; unloaded before voice |
| | Queue: voice job waits for the GPU lock | PASS | waited 8.8 s |
| | Failures | none | |
| Runtime / installer | Backend build (PyInstaller, DLL check, smoke) | PASS | health ok, schema 0014, 8 workflows |
| | Desktop build: setup.exe, portable.zip, SHA256SUMS | PASS | `release/0.20.0/` (not committed); zip step fixed (commit ecd6525) |
| | Packaged backend: app usable without runtime | PASS | after fix 963ad22 (first run FAIL: languages offered with no engine) |
| | Runtime folder configuration, health check, model discovery (pinned revisions) | PASS | packaged and portable |
| | Real generation through the packaged backend | PASS | 3.6 s audio |
| | Storage relocation | PASS | voice data folder on a new location; audio stored there |
| | Stop / restart / recovery | PASS | engine stops with the service (0 workers left); settings, profiles, audio persist; generation after restart |
| | Unpacked portable.zip (new folder `G:\CineForge-portable-test\0.20.0-20261209-135307`) | PASS | same checks |
| | No administrator dependency | PASS | all checks ran unelevated |
| | Model weights not packaged | PASS | installer 30 MB, portable 41 MB; no weights inside |
| | Model downloads off C: by default | PASS | `install-voice-runtime.ps1` refuses the system drive unless `-AllowSystemDrive` |
| | Voice data off C: by default | PARTIAL | voice data follows the CineForge data folder; for an installed (non-portable) app that is `%LOCALAPPDATA%` on C:. Model & Runtime warns "on the system drive" and the folder can be moved (tested). Portable builds keep data beside the program. Default not changed in 0.20.0 to avoid moving existing data |
| | Running the NSIS installer | NOT TESTED | would upgrade the owner's installed app; not done |
| | Clean standard-user machine | NOT TESTED | no clean machine available |
| Regression | Backend suite, Windows (PS 5.1, conda `cineforge`, FFmpeg 8.1) | PASS | 335 passed, 1 skipped (`windows_tests_backend.log`); covers the 8 workflows, AI Director/screenplay, storyboard/image (GPU coordination), Audio Studio, Editing, Final Film, backup/restore, CPU Standard / GPU Production mode, local-only operation, Voice Studio |
| | Frontend suite, Windows | PASS | Vitest 34 passed (7 files); tsc clean; eslint 0 errors (1 pre-existing warning) |
| | Real LLM/ComfyUI runs of all 8 workflows end to end | NOT TESTED | the suite uses deterministic engines; real engines were exercised in the GPU and voice runs above |
| | Tests weakened to pass | none | the only test change adds a check (no generation without an installed engine) |

### Verdict
0.20.0 is a **release candidate, not production-ready**. All automated and machine-measured criteria pass, but
critical human criteria remain open: human listening for English, Hindi and Gujarati, and real-microphone use of the
guided trainer. Gujarati remains **experimental**. Not run: the NSIS installer over an existing installation and a
clean standard-user machine.
