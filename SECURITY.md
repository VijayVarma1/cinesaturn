# Security policy

## Reporting a vulnerability

Please **do not open a public issue** for security problems.

Report privately through **GitHub private vulnerability reporting** (Security → Report a vulnerability) once the
public repository exists. An additional contact address will be published here by the maintainer:

> **Security contact: _to be confirmed by the maintainer before publication_**

Include the version, Windows build, the component affected, steps to reproduce and the impact you expect. We aim to
acknowledge a report within 7 days and to agree a disclosure date with you. Please give us a reasonable time to fix
the problem before public disclosure.

## Supported versions

| Version | Supported |
|---|---|
| 1.0.x | yes |

## Scope

In scope:

- The local service (FastAPI) and its loopback HTTP API, including host-header checks.
- The desktop shell (Tauri) and the way it starts and stops the local service.
- File and path handling: imports, exports, backups, restore, storage relocation, clean-up.
- Voice Studio consent records, revocation and audit, and the handling of recorded voices.
- The Piper runtime installer and voice downloads (checksum verification).
- The Windows installer and portable build.

Out of scope (report upstream instead): vulnerabilities in ComfyUI and its custom nodes, Ollama, FFmpeg, Piper,
Python, Node.js, model weights or other third-party software Cinesaturn does not ship.

## Known limitations (by design in 1.0.0)

- The local API listens on `127.0.0.1` only, but there is **no per-session token**: other programs running on the
  same computer under any account can reach it, as with Ollama and ComfyUI.
- Studio backups are plain zip files with SHA-256 checksums; they are **not encrypted**. Store them like the
  originals.
- The installer and executables are **not code-signed**.

## Privacy-sensitive data

Cinesaturn stores projects, documents, generated media, voice recordings, voice profiles and consent records only in
the user's storage folder on their own computer. It has no telemetry, no update checks and no accounts. Logs contain
paths and error codes, never prompts, scripts, document text, audio or transcripts. When reporting a problem, never
attach project content, recordings or consent records.
