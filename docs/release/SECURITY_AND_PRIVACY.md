# Security and privacy statement

CineForge AI Studio is **local-first**: your projects, documents and incident reports stay on your computer.

## What CineForge does not do
- No account, sign-in or licence server.
- No telemetry, analytics, crash reporting or usage statistics.
- No automatic update checks or downloads.
- No uploads of projects, documents, prompts or media.
- No external fonts, scripts or images in the user interface (everything is bundled).
- No mandatory cloud service or API key.

## Network connections (complete list)
*Settings → Network and privacy* shows the live list.

| Connection | Address | Purpose | Default |
|---|---|---|---|
| CineForge user interface → CineForge service | `127.0.0.1:38100-38149` | The app talking to its own local service | always |
| Service → Ollama | `127.0.0.1:11434` | Local text and vision models | enabled; used only if Ollama is running |
| Service → ComfyUI | `127.0.0.1:8188` | Local image generation | enabled; used only if ComfyUI is running |
| Service → LM Studio / llama.cpp | `127.0.0.1:1234` / `127.0.0.1:8080` | Optional local text runtimes | disabled |
| Windows SAPI, Piper, FFmpeg | local processes | Speech and rendering | no network |

Every enabled connection is to this computer. A provider marked `local` must point at a loopback address, or
CineForge refuses the configuration.

**Remote AI providers** (any non-local address) are refused unless an administrator sets `allow_remote_providers: true`
in `config\ai_providers.json` and marks the provider `remote`. That is a deliberate, visible decision.

## Offline mode
Set `"offline": true` in `settings.json` in the storage folder, then restart CineForge. In offline mode a remote
provider is refused even when it is allowed in the configuration, and the app works fully without a network
connection. AI features need the local runtimes (Ollama and ComfyUI) installed and running.

## Protection of the local service
- It binds to `127.0.0.1` only and is never reachable from other computers. On Windows it uses an exclusive bind.
- It accepts only `Host: 127.0.0.1` or `localhost`, which defeats DNS-rebinding attacks from web pages.
- Cross-origin requests are allowed only from the CineForge window.
- The window's content security policy permits connections only to `127.0.0.1`: no frames, plug-ins or form posts.
- One service runs per storage folder (OS file lock). It stops when the window closes.
- **Limitation:** other programs running on the same computer under the same user can reach the loopback port, as
  they can for Ollama and ComfyUI. A per-session access token is planned.

## Data handling
- **Logs** (`data\logs\cineforge.log`, rotating, at most 5 × 5 MB) record request IDs, paths, durations and safe error
  codes. They never record prompts, scripts, document text, incident narratives or file contents.
- **Uploads** are streamed to disk with size limits (documents 50 MB, audio 200 MB, reference images 20 MB / 40
  megapixels) and checked by content, not by file name.
- **Files** are referenced by relative path inside the data folder, with SHA-256 checks. A changed file is never used
  silently.
- **Deletion:** CineForge never deletes your projects or media. Clean-up moves files to a recycle folder with a
  manifest; uninstall leaves your data in place.

## Industrial Safety LFI material
Incident reports and evidence stay in your data folder and are processed only by local models. Use synthetic
material for testing. Follow your organisation's classification rules for where the data folder may live and how
backups are stored.

## Reporting a problem
Collect `data\logs\cineforge.log`. It contains no content, but review it before sharing anyway. Also include
the output of `cineforge-backend.exe check`.
