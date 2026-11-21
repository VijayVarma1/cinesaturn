# Phase 8 — Test report (v0.14.0)

Date 2026-11-21.

## Automated
| Suite | Result |
|---|---|
| Backend pytest (dev VM, FFmpeg 4.4), all 23 files in two halves | **227 passed** (116 + 111), 0 failed |
| New: `tests/test_hardening.py` | 9 passed — request ID and path-only logging; job outcome codes without content; `safe_error`; clean-up end to end (confirm required, unknown IDs skipped, manifest, DB untouched); audio upload validated first, bounded, streamed; decompression bomb refused; every Ollama model bounded; provider always sends `num_predict`; diagnostics without content |
| New: `tests/test_render_text_layout.py` | passed — measured wrap, overflow/control-character QA, real FFmpeg cards in 16:9, 9:16, 1:1 |
| Frontend `tsc -b` | clean |
| Frontend ESLint | 0 errors (1 pre-existing warning, unrelated) |
| Frontend Vitest (isolated copy, jsdom) | **12 passed** |
| Test temp data after a full run | 45 MB (previously up to ~900 MB leaked per run) |

## Live (Windows workstation, backend 0.13.2 code reloaded with the Phase 8 changes)
| Check | Result |
|---|---|
| `X-Request-ID` header on `/api/health` | present |
| `/api/system/diagnostics` | 200 — Ollama 0.40.16 online, ComfyUI 0.46.0 online, SAPI online, Piper offline (optional, not a problem), FFmpeg 8.1 online; GPU idle, RTX 3060 1305/12288 MiB; 2491 GB free; 3 failed jobs in 24 h (earlier acceptance runs) |
| `/api/system/cleanup` (report only) | 239 candidates, 345 MB; **nothing moved** |
| Log file | start/ready/stopping lines only; no query strings or content |

## Still to run by the operator on Windows
1. `npm install` in `frontend\`, then `.\scripts\windows\run-tests.ps1 -Frontend`.
2. `.\scripts\windows\run-tests.ps1` (full backend suite with FFmpeg 8.1) and `-RenderOnly`.
3. Restart the backend with `start-backend.ps1` (no `--reload`) and run `check-health.ps1`.
4. Look at Settings → Diagnostics and Storage clean-up; decide whether to move any items.
