# Poster & Banner Studio — technical reference

CineForge AI Studio 1.0.0. Status: **Phase 1 implemented**; acceptance:
[../release/POSTER_STUDIO_ACCEPTANCE.md](../release/POSTER_STUDIO_ACCEPTANCE.md) (approved proposal:
[docs/proposals/POSTER_BANNER_STUDIO_PROPOSAL.md](../proposals/POSTER_BANNER_STUDIO_PROPOSAL.md)). Brand kits, templates,
print-ready vector PDF with crop marks, CMYK and infographic blocks are Phase 2–3 and are **not** in this version.

## 1. What it does

A general-purpose studio for posters, banners and social-media designs, standalone or linked to a project of any of
the eight workflows. One design goes through:

1. **Brief.** A natural-language request becomes a structured brief (purpose, audience, headline, call to action,
   date, venue, contact, style, colours, picture description …). The structured-output text model (task
   `creative_concept`, Qwen3 14B by default) organises the request; a **fact guard** removes any date, number, month,
   price, phone number, e-mail or web address that is not in the request, and lists what it removed. "Write it myself"
   fills the brief without the AI.
2. **Artwork.** A text-free picture from the existing Image Studio engine (same image task, model registry, quality
   profiles, ComfyUI provider and cache isolation, GPU coordinator, technical validation). The negative prompt always
   includes text, letters, logos and watermarks. A generation that fails the technical check (blank or
   noise-corrupted) is marked failed with the reasons and never offered. Optional upscaling with Real-ESRGAN x4plus. The user's own picture
   or logo can be used instead.
3. **Layout.** "Accept and lay out" places the artwork full-bleed, gradient shades for legibility and every text field
   of the brief as a separate text layer. Everything is editable.
4. **Text.** Shaped with HarfBuzz and drawn as vector outlines from bundled OFL fonts (§4).
5. **Checks, versions, approval, export, Asset Library** (§6–§8).

## 2. Components

```mermaid
flowchart TD
    UI["PosterStudio.tsx<br/>list · brief · artwork · layers · canvas · properties · checks · versions · export"]
    UI -->|/api/design| API[app/api/design.py]
    API --> SVC[app/design/service.py]
    SVC --> BR[brief.py<br/>schema · fact guard]
    SVC --> DOC[document.py<br/>JSON model → SVG]
    DOC --> TL[textlayout.py<br/>uharfbuzz shaping, wrapping, outlines]
    TL --> FN[fonts.py + fonts/<br/>OFL fonts, fallback chains]
    SVC --> QA[qa.py]
    SVC --> RD[render.py<br/>resvg-py]
    QA --> RD
    SVC --> JOBS[AI jobs<br/>creative_concept task]
    SVC --> IMG["Image Studio engine<br/>model_registry · profiles · ComfyUI provider · gpu.acquire · validation"]
    IMG --> CUI[ComfyUI<br/>SDXL + UpscaleModelLoader]
    SVC --> DB[(design_documents · design_versions<br/>design_artworks · design_exports)]
    SVC --> AL[Asset Library<br/>assets table]
```

| Part | File | Notes |
|---|---|---|
| API | `backend/app/api/design.py` | 22 routes under `/api/design` |
| Service | `backend/app/design/service.py` | designs, brief jobs, layout, artwork jobs, uploads, versions, review, compare, export, Asset Library |
| Document | `backend/app/design/document.py` | schema v1, validation, SVG |
| Text | `backend/app/design/textlayout.py`, `fonts.py`, `fonts/` | §4 |
| Checks | `backend/app/design/qa.py` | §6 |
| Rendering | `backend/app/design/render.py` | resvg-py, 200 MP limit |
| Presets | `backend/app/design/presets.json`, `presets.py` | §5 |
| Models | `backend/app/models/design.py`, migration `0017_design_studio` | additive, 4 tables |
| ComfyUI upscaling | `ComfyUIProvider.upscale_models()`, `upscale_image()` | built-in `UpscaleModelLoader` + `ImageUpscaleWithModel` |
| UI | `frontend/src/pages/PosterStudio.tsx`, `api/design.ts`, `styles/poster.css` | sidebar "Poster & Banner Studio" |

## 3. Design document (schema 1)

```json
{"version": 1,
 "canvas": {"width": 2000, "height": 3000, "dpi": null, "bleed": 0, "safe": 80, "background": "#14161c"},
 "layers": [
  {"id": "…", "type": "image", "name": "Artwork", "x": 0, "y": 0, "w": 2000, "h": 3000, "rotation": 0, "opacity": 1,
   "hidden": false, "locked": true,
   "image": {"file": "artwork/artwork_3_ultra_hd.png", "source": "artwork", "fit": "cover", "iw": 3328, "ih": 4864, "artwork_id": 3}},
  {"id": "…", "type": "shape", "name": "Shade (top)", "shape": {"kind": "gradient", "color": "#000000",
   "from_opacity": 0.8, "to_opacity": 0, "direction": "down"}, "…": "…"},
  {"id": "…", "type": "text", "name": "Headline", "text": {"content": "सुरक्षा पहले", "role": "headline",
   "family": "Poppins", "weight": 800, "size": 170, "color": "#ffd60a", "align": "center", "valign": "top",
   "line_height": 1.15, "letter_spacing": 0, "shadow": {"color": "#000000", "blur": 20, "dx": 0, "dy": 8, "opacity": 0.55},
   "outline": null, "required": true}, "…": "…"}]}
```

Coordinates are pixels of the canvas at 1×. Image files must be inside the design's folder (paths with `..`, a drive
or a leading slash are refused). At most 80 layers, 20 000 px per side. `document.to_svg()` builds the SVG; the editor
receives it with API image links, exports with relative links (resvg `resources_dir` = the design's folder). Text is
never an SVG `<text>` element, so nothing depends on fonts at render time.

## 4. Text: shaping, fonts and languages

**Why not the SVG renderer's own text engine.** The Phase 0 test (15 Dec 2026) rendered seven scripts with resvg's
built-in text and compared them with Chromium: Devanagari, Tamil, Telugu and Malayalam matched (ink IoU ≥ 0.966), but
Bengali ra-phala was broken (প্র drawn as প্‌র) and characters a font lacked were drawn as boxes instead of falling
back. With HarfBuzz (uharfbuzz 0.57.0, Apache-2.0) shaping and glyph outlines, all scripts were correct, including
Bengali conjuncts.

**Pipeline.** `textlayout.layout()`:
1. Font chain for the layer: the chosen family/weight → the Noto family for each script in the text (serif where the
   family is serif and one exists) → Noto Serif/Sans → Noto Sans.
2. Runs: each character goes to the first font that has it; combining marks, ZWJ/ZWNJ and spaces stay with the run
   before them, so a cluster is never split between fonts.
3. Each run shaped with HarfBuzz (`kern`, `liga`, script and language guessed per segment).
4. Letter spacing added after the last glyph of each cluster only (Indic conjuncts stay joined).
5. Greedy wrapping at spaces to the box width; paragraphs on line breaks; line height × size; left/centre/right and
   top/middle/bottom.
6. Glyph outlines (quadratic/cubic) → one SVG path per layer.
7. Reports width, height, lines, overflow (height or a word wider than the box), fallback characters and characters no
   font has (shown as errors; never dropped silently).

**Bundled fonts** (`backend/app/design/fonts/`, 7 MB, all SIL Open Font License 1.1, licence files beside them):

| Family | Weights | Scripts | Source |
|---|---|---|---|
| Poppins | 400, 600, 700, 800 | Latin, Devanagari | github.com/google/fonts (ofl/poppins) |
| Noto Sans / Noto Serif | 400, 700 | Latin, Greek, Cyrillic | notofonts.github.io |
| Bebas Neue, Anton | 400 | Latin (display) | github.com/google/fonts |
| Noto Sans Devanagari, Gujarati, Bengali, Tamil, Telugu, Kannada, Malayalam, Gurmukhi, Oriya | 400, 700 | fallback per script | notofonts.github.io |
| Noto Serif Devanagari, Gujarati | 400, 700 | serif fallback | notofonts.github.io |

Languages offered in the brief: English, Hindi, Marathi, Gujarati, Bengali, Tamil, Telugu, Kannada, Malayalam,
Punjabi (Gurmukhi), Odia. Right-to-left scripts (Urdu, Arabic) are **not** laid out correctly in this version (no
bidi reordering) and are not offered.

## 5. Formats and quality levels

Defaults in `presets.json`; a `design_presets.json` in the config folder overrides or adds entries by id.

- **29 categories**, **11 styles** (each adds a prompt phrase), **30 formats**: print A4–A0 (mm, DPI, bleed, safe
  margin), digital posters, banners (including roll-up, exhibition and stage backdrops in mm at low DPI), social sizes
  (marked "check the platform's current specification").
- mm formats: `px = round(mm / 25.4 × dpi) + 2 × bleed`. A4 at 300 dpi = 2480 × 3508 px + 35 px bleed per side.
- **Native artwork size** = the SDXL size (about 1 MP: 1024², 1152×896, 896×1152, 1216×832, 832×1216, 1344×768,
  768×1344, 1536×640, 640×1536) closest in aspect ratio (log-ratio distance) to the canvas.

| Level | Artwork | Method | Label stored and shown |
|---|---|---|---|
| SD | native | generated | "generated at native size" |
| HD | native × 2 | Real-ESRGAN x4plus, Lanczos 4× → 2× | "upscaled 2x with Real-ESRGAN x4plus (detail is enhanced, not newly generated)" |
| Super HD | native × 3 | Real-ESRGAN x4plus, Lanczos 4× → 3× | "upscaled 3x …" |
| Ultra HD | native × 4 | Real-ESRGAN x4plus | "upscaled 4x …" (maximum) |

**Measured on the RTX 3060 12 GB** (Phase 0, `scripts/windows/voice/upscale_live_check.py`, 15 Dec 2026):
Juggernaut XL 832 × 1248, 30 steps, cold start including model load: **77.1 s**, GPU memory peak **11.4 GB** of 12.
Real-ESRGAN x4plus 832 × 1248 → 3328 × 4992: **14.3 s**, peak **8.6 GB**; PNG 18.0 MB, JPEG q92 2.4 MB. Lanczos 4×→2×
1.0 s, 4×→3× 2.0 s. (A repeated identical upscale returned in 0.06 s from ComfyUI's cache; that is not a measurement.)
Visual result: sharper edges, smoothed fine texture — consistent with the "enhanced, not newly generated" label.

**Not offered yet:** diffusion-based tiled refinement (needs VRAM measurements first; ComfyUI_UltimateSDUpscale is
GPL-3.0 and would be user-installed like IPAdapter Plus; ComfyUI-TiledDiffusion contains CC BY-NC-SA code and is
excluded).

## 6. Checks (`qa.py`)

Each finding: level (error / warning / info), code, message, suggested fix, layer.

| Code | Level | Rule |
|---|---|---|
| `text_overflow` | error | layout taller than the box, or a word wider than the box |
| `missing_glyphs` | error | characters no bundled font has |
| `fallback_font` | info | characters drawn by a fallback font |
| `off_canvas`, `clipped`, `in_bleed` | error | text box outside the canvas, cut at the edge, or in the bleed |
| `outside_safe` | warning | closer to the edge than the safe margin |
| `text_overlap` | warning | two text ink boxes overlap |
| `low_contrast` | error (warning with outline/shadow) | 10th-percentile WCAG ratio of the text colour against the rendered background (text hidden, ≤ 600 px wide render) below 3:1 (≥ 32 px, or ≥ 24 px bold) or 4.5:1 |
| `required_missing`, `required_empty` | warning / error | a brief role without a text layer; a required layer empty |
| `distorted` | warning | "Stretch" fit more than 2 % out of proportion |
| `low_dpi` / `dpi` | error < 100, warning < 150, else info | effective DPI of an image on print and mm-banner formats |
| `upscaled_view` | warning | image shown > 1.5× its pixels on digital formats |
| `check_artwork` | info | generated artwork: look for stray letters, logos or watermarks |

Checks never change the design and never approve it. Automatic detection of painted text in the artwork is not
implemented (a vision-model check is possible later); the reminder covers it.

## 7. Versions, approval and comparison

- *Save version* stores the normalised document, the brief, a SHA-256 digest, a preview PNG (≤ 640 px) and the check
  results. Saving an unchanged document is refused (409).
- Review: approve / reject / reopen. Approval re-computes the digest and is refused while the version has check
  errors unless the reviewer acknowledges them (`acknowledge_qa`).
- *Compare* lists added, removed and changed layers with the changed fields (e.g. `text.content`, `x`).
- *Restore* copies a version into the working copy (after checking its images still exist); versions are never
  modified.

## 8. Export and Asset Library

- Formats PNG, JPEG, WebP, PDF; scale 0.05–8 of the canvas; JPEG/WebP quality 40–100. Limit 200 megapixels per export
  (about A0 at 300 dpi); larger requests are refused with the size.
- The file is opened again after writing (`verify_export`: decodes, size matches; PDF one page with the expected
  size). Recorded: size, DPI, bytes, SHA-256, render and total time, version, approved or not, colour statement.
- Metadata: PNG iTXt and JPEG comment with title, design id, version, size, DPI, artwork ids, creation time and
  "sRGB (screen)". PDF: title, creator, subject; one page at the design's DPI (72 dpi for pixel formats) containing
  the rendered image.
- **Colour:** RGB/sRGB only. No CMYK conversion and no ICC press profile in this version.
- *Add to Asset Library* (design linked to a project; PNG/JPEG/WebP): the file is copied to
  `assets/project_<id>/designs/` and listed as a candidate image asset with its design, version and export ids; it is
  reviewed there like any other asset.

## 9. Storage

| What | Where (under the storage root's data folder) | Backed up |
|---|---|---|
| Design folder | `design/design_<id>/` | with the data folder |
| Artwork (native and upscaled), uploads, logos | `design/design_<id>/artwork/` | yes |
| Version previews | `design/design_<id>/previews/` | yes |
| Exports | `design/design_<id>/exports/` | yes |
| Exports added to a project | `assets/project_<id>/designs/` | yes |
| Upscale model | `ai-engine/models/upscale_models/RealESRGAN_x4plus.pth` (67 MB) | no (model file) |

No path is hard-coded: everything follows `DATA_DIR`, which follows the storage root chosen in Settings. Nothing is
relocated automatically. ComfyUI also keeps its own copies of generated images in its output folder (as for Image
Studio).

## 10. GPU

Artwork jobs run under the process-wide GPU lock after `gpu.acquire(db, "image")` makes ComfyUI the verified owner
(text models are unloaded first). One artwork job per design at a time. Upscaling runs in the same ComfyUI session
right after generation. Brief drafting uses the text model through the normal AI job path (GPU owner "text"). Editing,
checks and export run on the CPU. Without an NVIDIA GPU (Standard mode) everything except artwork generation and
AI upscaling works; your own pictures can be used.

## 11. Third-party components

| Component | Version | Licence | Use | Shipped |
|---|---|---|---|---|
| uharfbuzz (HarfBuzz) | 0.57.0 | Apache-2.0 (HarfBuzz: MIT "Old MIT") | shaping, glyph outlines | in the backend package |
| resvg-py (resvg) | 0.5.0 | MIT (resvg: Apache-2.0 OR MIT) | SVG rasterising | in the backend package |
| Fonts (Noto, Poppins, Bebas Neue, Anton) | see §4 | OFL-1.1 | text | in the backend package |
| Real-ESRGAN x4plus weights | v0.1.0, SHA-256 `4fa0d389…d682f1` | BSD-3-Clause (Xintao Wang) | upscaling | **not** bundled; downloaded into the user's ComfyUI model folder |
| Pillow, ReportLab, pypdf | existing | existing | encoding, PDF, verification | existing |

Evaluated and not used: Polotno (commercial licence), TOAST UI Image Editor (archived), Penpot (server product),
PosterCraft (FLUX.1-dev non-commercial weights), ComfyUI-TiledDiffusion (CC BY-NC-SA parts), 4x-UltraSharp
(CC BY-NC-SA). See the proposal for the full comparison.

## 12. Known limitations (Phase 1)

- No brand kits, templates, crop marks, vector-text PDF or CMYK; PDF holds the rendered image.
- No right-to-left text; no automatic hyphenation; wrapping only at spaces.
- Canvas handles ignore rotation (a rotated layer is selected by its unrotated box).
- Painted text in generated artwork is not detected automatically.
- Social-media sizes must be checked against each platform's current specification.
