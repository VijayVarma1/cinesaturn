# Changelog

All notable changes are recorded here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased] — publication preparation (version stays 1.0.0)

No new features. Preparation for publishing the source code:

- **Renamed** the product to **Cinesaturn** in user-facing text, documentation and the tutorial. Internal
  identifiers are unchanged for compatibility with existing installations: the installer product name and
  identifier, executable names (`cineforge-backend`, `cineforge-desktop`), `CINEFORGE_*` environment variables, the
  storage folders (`CineForgeStudio`, `CineForgeData`), browser-storage keys and the database.
- **Licensed** Cinesaturn's own code under the Apache License 2.0 (`LICENSE`, `NOTICE`); contributions use the
  Developer Certificate of Origin (`DCO`).
- **Added** `CONTRIBUTING.md`, `SECURITY.md`, `CODE_OF_CONDUCT.md` (Contributor Covenant 2.1), issue and pull-request
  templates, GitHub Actions workflows, and the free-and-open-source and licence-compatibility policies.
- **Removed personal and machine-specific values** from tracked code, tests and public documentation; build scripts
  read the toolchains folder from `CINEFORGE_TOOLCHAINS` or a git-ignored per-machine file.
- **Corrected** the README storage estimate for the full model set (about 110 GB measured, plus the ComfyUI runtime).

## [1.0.0] — first release (not yet published)

The first complete build, accepted on the reference workstation (Windows 11, NVIDIA RTX 3060 12 GB) and not yet
published. Detailed notes: [docs/release/RELEASE_NOTES.md](docs/release/RELEASE_NOTES.md). Highlights:

- Eight workflows on one shared production engine: AI Filmmaking, Industrial Safety LFI, Product Explainer,
  Corporate Films, Education & Training, Documentaries, Marketing & Promotional, Creative Storytelling.
- Stage pipeline with approval gates; versioned briefs, concepts, screenplays, storyboards and timelines.
- AI Director, screenplay and storyboard engines on a local text model (Ollama).
- Image generation (SDXL, IP-Adapter references, per-shot model choice, discovery and validation of SDXL
  checkpoints) and video generation (Wan 2.2 movement and lip sync) in a local ComfyUI with automatic lifecycle.
- Voice Studio with recorded consent, revocation and audit; Piper text-to-speech; Windows SAPI.
- Audio Studio, Editing Studio, Final Film with Production QA, contact-sheet and full-film review, exact-file
  approval.
- Poster & Banner Studio, Asset Library, Production overview and export.
- GPU coordination between engines, storage locations and recommendations, verified backups and restore, clean-up.
- Theme & Colour Palette Studio (201 themes), glass appearance, About menu with in-app documents and credits,
  96-lesson interactive tutorial.
