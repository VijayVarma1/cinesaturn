# Security policy

## Reporting a vulnerability

Please **do not report security vulnerabilities through public GitHub issues, discussions or pull requests.**

Report them privately with GitHub's **private vulnerability reporting**, which is enabled for this repository:

1. Open the repository on GitHub: <https://github.com/VijayVarma1/cinesaturn>.
2. Select the **Security** tab.
3. Select **Report a vulnerability** (or go straight to
   <https://github.com/VijayVarma1/cinesaturn/security/advisories/new>).
4. Fill in the form and submit it. You need to be signed in to GitHub. Only you and the maintainer can see the report.

A useful report contains:

- the Cinesaturn version (see **About**, or the `VERSION` file) and your Windows version and build;
- the component affected (for example the local service, the desktop shell, file and backup handling, Voice Studio,
  the Piper installer, or the installer);
- the steps to reproduce, with a minimal proof of concept if you have one;
- what an attacker could achieve and under which conditions (for example "another program on the same computer");
- any suggested fix or mitigation.

Do not include real project content, voice recordings, consent records or other personal data in a report.

The maintainer will acknowledge the report, assess it, keep you informed in the private advisory and agree on
disclosure with you. Please allow reasonable time for a fix before disclosing the problem publicly. There is no
bug-bounty programme.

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
