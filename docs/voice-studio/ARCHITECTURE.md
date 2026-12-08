# Voice Studio — architecture

Voice Studio is a **shared platform capability**, not a ninth workflow. Every workflow, Audio Studio and Editing
Studio use it through one backend service (`app/voice/`). It turns written text into speech in the voice of an
**authorised** speaker, in English, Hindi, Gujarati and the other languages that passed CineForge's own tests.

## 1. Principles
* **Consent first.** Nothing is prepared or generated from a person's recordings unless a consent record for that
  profile is active and covers the action and the language. Uploading audio never implies authorisation.
* **Local only.** Models, recordings, transcripts and generated audio stay on this computer. No cloud engine,
  no cloud fallback, no telemetry. Downloads happen only in the explicit runtime installer.
* **Honest capability.** Languages and delivery controls are labelled *supported*, *experimental* or *unavailable*
  from CineForge's measured matrix (`MODEL_EVALUATION.md`), not from model cards. Voice cloning here is
  **reference conditioning** (the engine listens to a short reference clip at generation time); CineForge does not
  fine-tune or "train" a model, and the UI never says it does.
* **The app works without it.** The voice runtime is optional; without it Voice Studio shows its install page and
  the rest of CineForge (SAPI/Piper speech, every workflow) is unchanged.
* **One GPU owner at a time** through the existing GPU coordinator (Ollama ↔ ComfyUI ↔ voice).

## 2. Process layout
```
CineForge backend (conda "cineforge", Py 3.12; no torch)           Voice runtime (isolated, optional)
  app/voice/  service, consent, profiles, ingestion, library ...     <voice runtime dir>\envs\maya  (Py 3.12, torch cu128)
  app/voice/runtime.py  ── starts / stops ───────────────────────►   backend\voice_runtime\worker.py --engine maya2-native
                         ◄── HTTP JSON on 127.0.0.1:<port> ──────    engines\maya_engine.py (Maya 2 Native)
  app/ai/gpu.py  owner: idle | text | image | voice                 <voice runtime dir>\envs\qwen  → qwen_engine.py
  FFmpeg (existing) post-processing                                  <voice runtime dir>\envs\tools → ASR, speaker check (CPU)
```
* The backend never imports torch or a model library. Each engine runs in its own environment under the voice
  runtime folder (default `<CineForge>\ai-engine\voice`, configurable; never the system drive by default), so
  model dependencies cannot break the backend (`cineforge`) or ComfyUI (`cineforge-ai`) environments.
* `worker.py` is a small stdlib HTTP server bound to 127.0.0.1 only, started on demand with a random port and a
  per-start token; it serves one engine. It exits on `/shutdown`, when its parent backend disappears, or when the
  GPU coordinator stops it.

## 3. Engine adapter contract (model-independent)
Worker side (`backend/voice_runtime/engines/base.py`) and backend side (`app/voice/engines.py`) share the contract:

| Operation | Meaning |
|---|---|
| `health_check()` | engine reachable, model loaded?, device, reserved VRAM |
| `supported_languages()` | publisher claim per language; the backend overrides it with the measured matrix |
| `get_capabilities()` | cloning kind (`reference_conditioning`), fine-tuning (always `false` today), controls with status, sample rate, reference length limits |
| `prepare_reference(key, wav, transcript, lang)` | conditions the engine on a prepared reference clip (cached in memory; rebuilt after reload) |
| `generate_speech(text, lang, reference, settings, out_wav)` | one segment → WAV |
| `unload()` | frees model memory; the coordinator additionally stops the process to *prove* release |

Adding an engine = an engine module + an entry in the engine registry (`config/voice_engines.json`): id, environment,
module, measured language matrix, licence. Fallback goes only to another engine whose matrix marks the language
*supported* or *experimental* and only when the user allowed it for that generation; there is no cloud fallback.

## 4. Backend components (`app/voice/`)
| Module | Responsibility |
|---|---|
| `storage.py` | voice data folder (configurable), per-profile layout, safe path resolution (no traversal), hashes |
| `consent.py` | consent records, scope checks (`require(profile, action, language)`), revocation, audit log |
| `profiles.py` | profile CRUD, versions (every change of recordings/references bumps the version), compare, export/restore, delete with confirmation |
| `ingestion.py` | upload / microphone take → validation (size, duration, sample rate, channels, decodability, silence, clipping, noise floor, speech activity) → normalised working copy; originals kept untouched |
| `transcripts.py` | user transcript or local transcription (Whisper in the tools environment, CPU) with Unicode NFC |
| `references.py` | builds prepared references (trim, mono 24 kHz, loudness, 3–15 s) per language from validated recordings |
| `registry.py` + `routing.py` | engines, measured language matrix, script detection (Latin / Devanagari / Gujarati), engine choice per language |
| `runtime.py` | worker lifecycle (start, health, stop), runtime status, installer status |
| `generation.py` | Text-to-Voice jobs on the existing `generation_jobs` table: segmentation, per-segment generation, stitching, cancel, retry, regenerate one segment |
| `postprocess.py` | FFmpeg: resample, channels, loudness (EBU R128), trim, silence between segments, fades, clipping and duration checks, WAV/MP3 |
| `quality.py` | indicators only (no invented overall score): duration, level, clipping, silence, noise floor, speech ratio, transcript match when ASR is installed |
| `library.py` | generated audio: browse, search, filter, sort, rename, export to a user-chosen folder, delete with confirmation |
| `trainer.py` | guided recording scripts (14 categories, EN/HI/GU/mixed), session coverage and completeness |
| `api/voice.py` | REST endpoints under `/api/voice/...` |

## 5. Data
Metadata in SQLite (additive migration `0014_voice_studio`); audio files in the voice data folder.

| Table | Holds |
|---|---|
| `voice_studio_profiles` | name, speaker display name, description, default language, status, version, storage folder, backup time |
| `voice_studio_consents` | speaker, relationship (self / authorised other), scope (clone, generate, languages, uses), statement, method, granted/expires/revoked times; never deleted while the profile exists |
| `voice_studio_recordings` | per file: original path + SHA-256, working copy, language, style, transcript, source (upload / microphone / trainer prompt id), measured checks, status |
| `voice_studio_references` | prepared reference clips per language with source recording, transcript, hash, profile version |
| `voice_studio_profile_versions` | snapshot of the profile's recordings/references per version, reason |
| `voice_studio_assets` | generated audio: text, segments, profile + version, engine + model revision, language, settings, files, project link, status |
| `voice_studio_audit` | consent / clone / generate / export / delete events (ids, no audio, no full text) |

The project-level table `voice_profiles` (Audio Studio speaker voices) is unchanged; a project speaker can now
point at a studio profile (`model_id = "voice-studio"`, `voice = <profile id>`).

Folder layout (voice data folder, default `<data dir>\voice_studio`, configurable to any drive):
```
Profiles\Profile_<id>\OriginalRecordings  (never modified, never deleted by cleanup)
                     \PreparedReferences  \Transcripts  \Metadata  \Versions
GeneratedAudio\Standalone\<asset id>\     GeneratedAudio\Projects\project_<id>\<asset id>\
Temporary\   (cleanup only removes files here)          Backups\  (profile export packages)
```
Models and environments live in the voice runtime folder, not in the data folder.

## 6. GPU
The coordinator gains a third owner, **voice**. `acquire(db, "voice")` releases Ollama or ComfyUI first (measured, as
before); acquiring text or image while voice owns the GPU stops the voice worker and confirms release by measuring
free VRAM (a stopped process holds no memory — the same rule already used for an exited ComfyUI). Voice jobs hold
the process-wide `GPU_LOCK` like every other GPU job, so nothing runs concurrently. CPU mode exists only for engines
whose measured matrix allows it (see `MODEL_EVALUATION.md`).

## 7. Integration
* **Audio Studio:** a speaker's voice can be a studio profile; takes generated that way are ordinary audio assets with
  extra metadata (profile, version, engine, model revision, language, settings) and are flagged *possibly outdated*
  when the profile's version changes. Nothing is regenerated silently.
* **Editing Studio:** generated audio is a first-class asset (timeline, mix, final render).
* **Workflows:** all eight use the same speaker → profile mapping (narrator and characters).
* **Backup / restore:** the voice data folder is included in studio backups even when it is on another drive.

## 8. Security and privacy
Paths are resolved inside the voice data folder only; exports go to a folder the user chose and that exists;
filenames are sanitised. The worker listens on 127.0.0.1 with a per-start token. Logs carry ids and counts — never
audio, never full transcripts. Deleting a profile removes its files after a typed confirmation and keeps an audit
line; it never touches project audio or other profiles.
