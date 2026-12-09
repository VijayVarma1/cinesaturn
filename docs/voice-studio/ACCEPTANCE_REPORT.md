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
