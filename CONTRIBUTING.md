# Contributing to Cinesaturn

Thank you for helping. Cinesaturn is a free, open-source, local-first AI film production studio. Contributions are
welcome under the terms below.

## Ground rules

1. **People approve, software proposes.** Cinesaturn never approves a generated asset, a stage or a final film on a
   person's behalf. Code, automation, agents or AI reviewers may add *evidence* for the reviewer; they must not
   record an approval.
2. **Local and free first.** No change may make a paid service, account, subscription, API key or cloud generation
   mandatory. Optional third-party services must be opt-in, clearly labelled and never selected silently.
3. **No telemetry, no hidden network calls.** Any new outbound connection needs a documented reason, must be started
   by the user and must appear in Settings → Network and privacy.
4. **Data safety.** Database migrations are additive only. Never delete or move user data, projects, voice data or
   backups without an explicit user action and confirmation.
5. **Licences.** Your contribution is licensed under the Apache License 2.0 (see *Licence compatibility*).

## Development environment

| Tool | Version |
|---|---|
| Windows 10/11 x64 (the only validated platform today) | — |
| Python | 3.12 |
| Node.js | 22.13 or newer (CI uses 22) |
| Git | any recent version |
| Optional for packaging | Rust (stable) and the Tauri prerequisites |

```powershell
# backend (the helper scripts in scripts\windows expect a conda environment named "cineforge")
conda create -n cineforge python=3.12
conda activate cineforge
pip install -r backend\requirements.txt
# without conda, any Python 3.12 virtual environment works for the tests and for:
#   cd backend ; python -m uvicorn main:app --host 127.0.0.1 --port 8000
# frontend
cd frontend
npm ci
```

Local AI runtimes (Ollama, ComfyUI, FFmpeg, Piper) are **not** needed for the automated tests: the tests mock them.
To try the application with real models, follow the README component matrix.

## Running

```powershell
.\scripts\windows\start-backend.ps1     # FastAPI on http://127.0.0.1:8000
.\scripts\windows\start-frontend.ps1    # Vite dev server on http://localhost:5173
```

## Tests and checks (all must pass before a pull request is merged)

```powershell
cd backend ; $env:CINEFORGE_COMFYUI_AUTOSTART = "0" ; python -m pytest ; cd ..
cd frontend ; npx tsc -b ; npx eslint src ; npx vitest run ; npx vite build ; cd ..
python scripts\release\export_tutorial_docs.py --check
python scripts\release\make_credits.py --check
python scripts\ci\check_links.py
python scripts\ci\check_license.py
python scripts\ci\privacy_scan.py
python scripts\ci\check_migrations.py
```

The same checks run in GitHub Actions (`.github/workflows/`). Do not weaken, skip or delete an existing test to make
a change pass; fix the cause or explain in the pull request why the test itself was wrong.

## Coding standards

- Python: type hints on public functions, small modules, docstrings that say *why*. Follow the style of the file you
  edit. User-facing messages must say what happened and what to do next.
- TypeScript/React: functional components, no new global state libraries without discussion, accessible markup
  (labels, roles, keyboard support). Run ESLint.
- Every behaviour change needs a test. Runtime-dependent code is tested with mocks; live checks belong in
  `scripts/windows/` and are run by maintainers on real hardware.
- Keep identifiers stable: internal names such as `cineforge-backend`, `CINEFORGE_*` environment variables,
  storage folder names and localStorage keys are kept for compatibility with existing installations.

## Pull request process

1. Open an issue first for features or behaviour changes; small fixes can go straight to a pull request.
2. Keep pull requests focused. Fill in the pull-request template, including the data-safety and licence checklists.
3. Sign off every commit (DCO, below).
4. A maintainer reviews; CI must be green.

## Developer Certificate of Origin (DCO)

Cinesaturn uses the [Developer Certificate of Origin 1.1](DCO) instead of a contributor licence agreement. By adding
a `Signed-off-by` line to a commit you certify the statements in the DCO file:

```
Signed-off-by: Your Name <your.address@example.com>
```

Add it automatically with `git commit -s`. Use a name and address you are happy to make public (a GitHub
`noreply` address is fine). Commits without a sign-off cannot be merged.

## Licence compatibility

- Cinesaturn's code is licensed under the **Apache License 2.0**. By contributing you agree that your contribution is
  licensed under it (Apache-2.0 section 5).
- **Do not copy code** from repositories licensed under GPL, AGPL, LGPL (except as an unmodified, separately linked
  library), SSPL, Elastic, "Sustainable Use", "Commons Clause" or other source-available licences, or from
  repositories **without a licence**. Reading them for ideas is fine; copying is not.
- Code from MIT, BSD, ISC, Apache-2.0 or other permissive sources may be included only with its copyright and
  licence notice preserved and recorded in `docs/release/THIRD_PARTY_NOTICES.md`.
- New dependencies must be permissive or weak-copyleft (MPL-2.0 file-level is acceptable) and must be added to the
  notices. Say in the pull request why the dependency is needed.
- **Never commit model weights, voices, datasets, generated media, user data or secrets.** A model's or voice's
  licence is separate from its code licence and may forbid commercial use or redistribution.

See also [docs/policy/LICENCE_COMPATIBILITY.md](docs/policy/LICENCE_COMPATIBILITY.md) and
[docs/policy/FREE_AND_OPEN_SOURCE_POLICY.md](docs/policy/FREE_AND_OPEN_SOURCE_POLICY.md).

## Code of conduct

Everyone taking part follows the [Code of Conduct](CODE_OF_CONDUCT.md).
