# Poster & Banner Studio — acceptance record

CineForge AI Studio 1.0.0 · 15 Dec 2026 · RTX 3060 12 GB, Windows 11 · commits `8e06e60` (proposal), `5827cea`
(Phase 0 + 1), `57ad1a8` (layout rules from acceptance), and the commit that adds this record (technical-check gate).

Scope: the approved proposal ([../proposals/POSTER_BANNER_STUDIO_PROPOSAL.md](../proposals/POSTER_BANNER_STUDIO_PROPOSAL.md)),
Phase 0 and Phase 1. Brand kits, templates, crop marks, vector-text PDF, CMYK and infographic blocks are Phase 2–3
and were **not implemented**. Technical reference: [../technical/POSTER_STUDIO.md](../technical/POSTER_STUDIO.md).

## 1. Phase 0 — verification before coding

| Question | Method | Result |
|---|---|---|
| Does resvg's own text engine shape Indian scripts? | 7 scripts rendered by resvg-py 0.5.0 and by Chromium with the same Noto fonts; ink overlap compared | Devanagari, Tamil, Telugu, Malayalam, Latin match (IoU 0.966–0.973). **Bengali ra-phala broken** (প্র → প্‌র), and characters a font lacks are drawn as boxes (Gujarati and Bengali punctuation). **Rejected for text.** |
| HarfBuzz shaping → outlines, resvg draws shapes only | uharfbuzz 0.57.0, same strings | All scripts correct, including Bengali conjuncts; per-character fallback works. **Adopted.** |
| Real-ESRGAN in the installed ComfyUI | `RealESRGAN_x4plus.pth` (SHA-256 `4fa0d389…d682f1`, BSD-3-Clause) in `ai-engine/models/upscale_models`; built-in `UpscaleModelLoader` + `ImageUpscaleWithModel` | 832×1248 → 3328×4992 in **14.3 s**, GPU peak **8.6 GB**; visually sharper edges, smoothed texture |
| Text-free artwork from SDXL | Juggernaut XL, negative prompt with text/letters/logos | 832×1248 in **77.1 s** cold (model load included), peak **11.4 GB**; no lettering in the picture |
| Libraries install on Windows (Python 3.12) | `pip install uharfbuzz==0.57.0 resvg-py==0.5.0` in the `cineforge` environment and the packaging environment | Installed from wheels; the packaged backend imports both (smoke test healthy) |

## 2. Automated tests

| Suite | Result |
|---|---|
| Backend (VM, all files) | **445 passed, 1 skipped, 0 failed** before the last two changes; `test_design_studio.py` **16 passed** after them |
| Frontend (vitest) | **143 passed** (18 files), incl. 3 Poster Studio tests and the updated tutorial tests; `tsc -b` clean; eslint 0 errors (1 earlier warning) |
| Tutorial registry | backend `test_tutorial_content.py` and frontend tutorial tests pass; `export_tutorial_docs.py` regenerated `docs/tutorial` (adds `06-design.md`) |
| Diagrams and links | every Mermaid block in ARCHITECTURE.md, POSTER_STUDIO.md and the tutorial renders; 48 Markdown files, 347 links, **0 broken** |

## 3. Acceptance on the RTX 3060 — the ten scenarios (§18)

`scripts/windows/voice/poster_acceptance.py`, run 15:56–16:09, in a **separate test workspace**
(`backend/data/test_output/poster_acceptance`: own database, data folder and config copy). The studio data root and
Sunrise were not opened. Real Qwen3 14B (Ollama) for briefs, real ComfyUI for artwork.

| # | Scenario | Canvas | Model → artwork | Artwork time | Exports (verified, SHA-256 = file) |
|---|---|---|---|---|---|
| 1 | Promotional poster (AI brief) | 2000×3000 | Juggernaut XL, SD 832×1216 | 26.4 s | PNG 6.9 MB, JPEG |
| 2 | Industrial safety, Hindi + English (AI brief, project-linked) | A3 300 dpi 3578×5031 | Juggernaut XL, HD 1664×2432 | 23.2 s + 12.2 s upscale | PNG → **Asset Library**, JPEG |
| 3 | Corporate banner | 1800×600 mm 100 dpi, 7165×2440 | **RealVisXL V5.0**, SD 1536×640 | 112.0 s (model switch + load) | PNG, JPEG |
| 4 | Educational infographic | 2048×2048 | Juggernaut XL, SD 1024² | 26.3 s | PNG, JPEG |
| 5 | Product advertisement + **regeneration with model switch** | Instagram 1080×1350 | Juggernaut XL Super HD 2688×3456, then RealVisXL Super HD | 24.2 + 12.2 s; 47.5 + 12.2 s | PNG, JPEG |
| 6 | Event poster, Gujarati | A4 300 dpi 2550×3578 | Juggernaut XL, SD | 25.3 s | PNG, JPEG |
| 7 | Social media story | 1080×1920 | Juggernaut XL, SD 768×1344 | 23.2 s | PNG, JPEG, WebP |
| 8 | Multilingual (English + 9 Indian scripts) | 2400×3200 | Juggernaut XL, SD | 23.3 s | PNG, JPEG |
| 9 | Print-size poster | A2 200 dpi 3355×4725 | Juggernaut XL, **Ultra HD 3328×4864** | 23.2 + 12.2 s | PNG 13.4 MB, JPEG, **PDF** 22.2 MB |
| 10 | Ultra HD export | 2000×3000 exported at 2× = **4000×6000** | Juggernaut XL, Ultra HD | 24.3 + 12.2 s | PNG 20.7 MB (render 22.7 s), JPEG |

| Requirement | Evidence |
|---|---|
| Correct dimensions | all 10 canvases equal their preset; every export's decoded size equals the request |
| Accurate text | in all 10, the shaped lines joined equal the layer text; **no missing glyphs**; scenario 8 used all nine Noto script fonts |
| No clipping | no `text_overflow`, `clipped`, `off_canvas` or `in_bleed` finding in any design |
| Typography | contrast measured from pixels: headlines 3.5–12.8:1; two real low-contrast warnings were reported (scenario 2 subheading 2.8:1, scenario 4 body 2.7:1) |
| Image quality | all 11 artworks passed the technical check (status `passed`); resolution checks were honest: SD artwork on the 1.8 m banner **21 dpi (error)**, on A4 **98 dpi (error)**, HD on A3 **140 dpi (warning)**, Ultra HD on A2 **198 dpi (info)** |
| Model selection | Juggernaut XL and RealVisXL V5.0 recorded per artwork |
| Regeneration | scenario 5: new artwork with another model and seed; the first one kept (2 artworks) |
| Version preservation | per design: v1 saved, edited (v2), compared (`y`, `text.content` changed), v1 restored and approved; v1's digest unchanged |
| Export integrity | 22 exports, all re-opened and verified, SHA-256 equal to the file on disk |
| Asset Library | the scenario 2 PNG is listed under the test project (`/api/assets`, candidate) |
| Standalone / project | 9 standalone designs, 1 linked to a project |
| Storage persistence | 10 designs listed from the database; every design folder has its exports |
| GPU stability | 11 generations + 5 upscales without an error; peak 11.2–11.4 GB of 12; after ComfyUI stopped: 1.85 GB used, 57 °C → 45 °C at the end |
| AI brief fact guard | scenario 1 kept the request's “Up to 40% off”, dates and venue; scenario 2 kept the exact Hindi headline; nothing invented, nothing removed. The AI added a call to action phrase (“Visit us today!”) — wording, not a fact, editable |

**Found by looking at the results and fixed** (`57ad1a8`): dates and venue printed twice (the AI repeated them in
the supporting text) → repeated fields are not placed twice; supporting text too small → larger; text on the 3:1
banner far too small (type scaled with the short side) → type scales with the area (banner headline 6 % → 13 % of
height). Re-run on the same ten designs (`poster_relayout.py`): all approved and exported, checks unchanged except the
expected ones. Contact sheets: `~/Downloads/CineForge-screenshots/poster-studio/01-…` (before) and `02-…` (after).

**Found and fixed after acceptance** (this commit): a generation that fails the technical check (blank or
noise-corrupted) is now marked failed with the reasons instead of being offered as artwork. Test added. Not yet in the
installed app (needs a rebuild).

## 4. Installed application

`build-backend.ps1` (smoke test: healthy, schema `0017_design_studio`, 8 workflows), `build-desktop.ps1`,
`reinstall-1.0.0.ps1`: installed app healthy `1.0.0 0017_design_studio`; the studio database was migrated with the
automatic backup. `check-sunrise-approval.ps1 -Label poster_studio`: Sunrise concept v3 approved, plan 4, stages 1–10
approved, final export completed, approved render unchanged.

Screen check: the installed app shows *Poster & Banner Studio* in the sidebar and the New design form, in the user's
Rainforest theme, with the storage folder `G:\CineForgeData\data\design`
(`~/Downloads/CineForge-screenshots/poster-studio/05-installed-app-poster-studio.jpg`). The user was using the studio
at that moment, so no further interaction was done on the screen; the editor, artwork, checks, versions and exports
were verified through the API in §3 and by the frontend tests, **not by clicking through the installed app**.

## 5. Not done / open

- Brand kits, templates, crop marks, vector-text PDF, CMYK, infographic blocks (Phase 2–3, not started).
- Diffusion-based tiled refinement for HD+ (needs VRAM measurements; not offered).
- Automatic detection of letters painted into artwork (a reminder is shown instead).
- Right-to-left scripts.
- Rebuild/reinstall to include the technical-check gate.
- The glassmorphism, About centre and user-manual task (11 Dec) — next, as agreed.
