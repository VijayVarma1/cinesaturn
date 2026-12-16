# Cinesaturn 1.0.0 — technical documentation

This folder is an index; the technical material lives in one place each, so nothing is duplicated.

| Topic | Document |
|---|---|
| Components, start-up, workflows, AI Director, images, cache isolation, video, voice, editing, GPU, database, API, storage, security, testing, deployment, task routing, Piper, themes, logging | [../ARCHITECTURE.md](../ARCHITECTURE.md) |
| Image models: registry, discovery, validation, measurements, licences | [../release/MULTI_MODEL_IMAGE_GENERATION.md](../release/MULTI_MODEL_IMAGE_GENERATION.md) |
| Image quality: root cause of the noise images, validation thresholds, profiles | [../release/IMAGE_QUALITY.md](../release/IMAGE_QUALITY.md) |
| ComfyUI start/stop | [../release/COMFYUI_LIFECYCLE.md](../release/COMFYUI_LIFECYCLE.md) |
| Installation, storage root, command line | [../release/INSTALLATION_AND_DEPLOYMENT.md](../release/INSTALLATION_AND_DEPLOYMENT.md) |
| Backup and restore | [../release/BACKUP_AND_RESTORE.md](../release/BACKUP_AND_RESTORE.md) |
| Security and privacy | [../release/SECURITY_AND_PRIVACY.md](../release/SECURITY_AND_PRIVACY.md) |
| Voice engines: evaluation, decisions, tests | [../voice-studio/MODEL_EVALUATION.md](../voice-studio/MODEL_EVALUATION.md), [../voice-studio/DECISIONS.md](../voice-studio/DECISIONS.md), [../voice-studio/TEST_STRATEGY.md](../voice-studio/TEST_STRATEGY.md) |
| Piper text-to-speech: source verification, files, measurements, limits | [PIPER.md](PIPER.md) |
| Theme & Colour Palette Studio: files, default theme, accessibility method | [THEMES.md](THEMES.md) |
| Poster & Banner Studio: document model, text shaping and fonts, quality levels and measurements, checks, export, storage, licences | [POSTER_STUDIO.md](POSTER_STUDIO.md); proposal: [../proposals/POSTER_BANNER_STUDIO_PROPOSAL.md](../proposals/POSTER_BANNER_STUDIO_PROPOSAL.md) |
| Portability foundations (X1): platform abstractions, Linux unit-test job, what is and is not supported | [PORTABILITY.md](PORTABILITY.md) |
| Diagram sources (Mermaid) | [../diagrams/README.md](../diagrams/README.md) |
| Tutorial content and its generator | `frontend/src/tutorial/content.json`, `scripts/release/export_tutorial_docs.py` → [../tutorial/README.md](../tutorial/README.md) |
