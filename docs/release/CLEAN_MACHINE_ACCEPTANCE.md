# Clean Windows 11 machine acceptance procedure

Purpose: prove CineForge installs and runs for a **standard user with no development tools**. Record each result as
PASS / FAIL / NOT RUN, with the date and the machine. Do not mark a step PASS unless it was actually performed.

## Environment
| Item | Required | Recorded |
|---|---|---|
| Windows 11 edition and build | Enterprise preferred (or Windows Sandbox on Pro/Enterprise) | |
| Account | Standard user, not administrator | |
| Absent | Python, conda, Node.js, npm, Git, WebStorm/VS Code, Rust | |
| FFmpeg | Approved copy available (or note "absent" and test the missing-FFmpeg message) | |
| GPU | Note model, or "none" | |
| Network | Note whether the test ran offline | |

**Where to run it.** Use a separate computer on which you are a standard user and which has no development tools,
such as a colleague's or corporate laptop. Windows Sandbox would also do, but enabling it needs administrator
rights, which are not available for this project (2026-11-28).

**Partial check on the build PC (does not replace this test):** in a new PowerShell window run
`$env:PATH = "$env:SystemRoot\System32;$env:SystemRoot"` and then
`& "$env:LOCALAPPDATA\CineForge AI Studio\backend\cineforge-backend.exe" check`. This shows that the packaged
service runs with no Python, conda or Node on PATH.

## Steps
| # | Step | Expected |
|---|---|---|
| 1 | `Get-FileHash` the installer and compare with SHA256SUMS | Hashes match |
| 2 | Run the installer as the standard user | No UAC prompt; installs to `%LOCALAPPDATA%\CineForge AI Studio` |
| 3 | Start CineForge | Splash, then the studio; no console window |
| 4 | Settings → Operating mode | Standard Mode without an NVIDIA GPU; image generation marked unavailable with a reason |
| 5 | Settings → Renderer | *Ready* if FFmpeg is present; otherwise a clear "not found" message and a path field |
| 6 | Settings → Network and privacy | All enabled connections local; telemetry none |
| 7 | Create a project, fill and approve the creative brief | Project and stage saved |
| 8 | Without Ollama: open AI Director | Clear message that the local text runtime is unavailable; app keeps working |
| 9 | Settings → Backups → Back up now, then Verify | Backup created and verified |
| 10 | Close the window; check Task Manager | No `cineforge-backend` or `cineforge-desktop` process remains |
| 11 | Restart | Project still there |
| 12 | Uninstall; check `%LOCALAPPDATA%\CineForgeStudio` | Data folder still present |
| 13 | Reinstall and start | Project still there |
| 14 | Portable zip in a user folder | Starts with its own `CineForgeData` |

## Result
Machine verification: ______ (who, date)   Human acceptance: ______ (who, date). Record them separately.
