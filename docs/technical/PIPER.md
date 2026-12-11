# Piper text-to-speech — technical reference (CineForge AI Studio 1.0.0)

Architecture and diagrams: [../ARCHITECTURE.md §21](../ARCHITECTURE.md#21-piper-runtime-and-voice-management).
User guide: the tutorial lesson "Piper text-to-speech" ([../tutorial/04-system.md](../tutorial/04-system.md)).

## Source verification (11 Dec 2026)

| Item | Choice | Evidence |
|---|---|---|
| Engine | piper-tts 1.9.0 (PyPI), Windows x64 wheel `cp39-abi3-win_amd64` | maintained Piper: github.com/OHF-Voice/piper1-gpl (Open Home Foundation); rhasspy/piper archived October 2025 (read-only, MIT); the maintained code is GPL-3.0-or-later |
| Interpreter | Python 3.12.10 embeddable, Windows x64 | SHA-256 `156c7eea…48c6da` from python.org's `windows-3.12.10.json` (last 3.12 release with Windows binaries) |
| Inference | onnxruntime 1.32.0 (CPU build; providers: CPUExecutionProvider, AzureExecutionProvider) | PyPI digest |
| Other wheels | numpy 2.5.5, protobuf 7.37.0, flatbuffers 25.12.19, packaging 26.4, pathvalidate 3.3.1 | PyPI digests; resolved with `pip download --platform win_amd64 --python-version 3.12 --only-binary=:all: piper-tts==1.9.0` |
| Voices | huggingface.co/rhasspy/piper-voices `voices.json` (191 voices, 64 language/region codes on 11 Dec 2026) | catalogue MD5 per file; licence per voice in its MODEL_CARD |

The exact URLs and SHA-256 values are in `backend/app/voice/piper.py` (`PYTHON`, `WHEELS`). A download whose size or
hash differs is deleted and the install stops. An upgrade is a code change that pins new versions; *Update* then
installs them (`update_available` when the installed `runtime_id` differs).

## Files

```
<storage root>\data\piper\            (or "piper_root" in config\audio.json)
  runtime\python\                     embeddable Python + site-packages (piper_tts, onnxruntime, numpy, …)
  runtime\worker.py                   CineForge worker (rewritten automatically when CineForge's version differs)
  runtime\runtime.json                versions, hashes, last validation
  catalogue.json                      cached voices.json (fetched_at, sha256)
  voices\<key>\                       .onnx, .onnx.json, MODEL_CARD, voice.json (metadata, sha256, licence, validation)
  previews\                           test syntheses (last 20 kept)
```

## Measured on the studio PC (live check, 11 Dec 2026)

Intel Core i9-12900K, 64 GB RAM, Windows 11, `scripts/windows/voice/piper-live-check.ps1` →
`backend/data/test_output/piper_live/piper_live_report.json`.

| Measurement | Result |
|---|---|
| Runtime download / installed | 72.4 MB / 164 MB; install incl. download 216 s on this connection |
| Voice download | 60.3–60.6 MB per medium voice; about 186–190 s each on this connection |
| Voices validated | en_GB-alba-medium (CC BY 4.0), hi_IN-pratham-medium (CC BY-NC-SA 4.0), en_US-ryan-medium (CC BY-NC-SA 4.0) |
| Speed | real-time factor 0.020–0.023 (e.g. 12.4 s of English speech in 0.25 s), plus 0.34–0.56 s model load per process |
| CPU / RAM | 8.2–9.8 s CPU time per process (multi-threaded; includes import and load); peak working set 223–252 MB |
| GPU | not used (CPU build of onnxruntime; no GPU provider) |
| Offline | synthesis with network access blocked in-process: succeeded |
| Corrupt model | a copy with 4 KB overwritten: validation refused ("changed since it was installed") |

The audio was checked by duration, peak and spectrogram (speech harmonics and sentence pauses); it was not
transcribed. The internet connection was not physically disconnected: offline behaviour was verified by blocking
network calls in the process and by the code path (synthesis performs no network request).

## Limits

Each voice speaks its own language only; pitch and emotion are not controllable; multi-speaker voices expose their
speaker names; the first install needs internet; onnxruntime needs the Microsoft Visual C++ 2015-2022 runtime (present
on the studio PC; not bundled — the error message names it).
