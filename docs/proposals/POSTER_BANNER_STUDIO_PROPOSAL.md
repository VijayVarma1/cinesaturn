# Poster & Banner Studio — technical feasibility and architecture proposal

CineForge AI Studio 1.0.0 · Status: **proposal for approval — no code written** · 15 Dec 2026

This proposal answers §19 of the Poster & Banner Studio requirement: what can be reused, what is new, which
third-party components could help (with licences), storage, GPU and resolution limits, and the effort. Items marked
**to verify** are open measurements or licence checks that come before the code that depends on them.

---

## 1. Summary of the recommendation

1. **Build a lightweight design workspace inside CineForge.** Do not embed an existing editor. The candidates are either
   commercial (Polotno), server products (Penpot), or canvas libraries that still need the whole editor written
   around them (Fabric.js, Konva) — see §8.
2. **Hybrid pipeline (as required):** artwork comes from the existing Image Studio engine (SDXL in ComfyUI, the same
   model registry, GPU coordination, cache isolation, validation and approval), generated **without text**. All words
   are **separate editable text layers**, rendered deterministically. The model never draws the headline.
3. **One design document, one renderer for export.** A design is a JSON layer document. The editor shows it as
   SVG in the app's WebView; exports rasterise **the same SVG** with resvg (Apache-2.0 OR MIT, text shaping by
   rustybuzz, a HarfBuzz port) at full output size. What you edit is what you export, independent of canvas size
   limits in the WebView.
4. **Resolution is honest:** SD is the model's native size; HD / Super HD / Ultra HD are produced by a named upscaler
   (Real-ESRGAN, BSD-3-Clause) and labelled as upscaled. Text and shapes are vector and stay sharp at any size.
5. **Phased delivery** (§11): a usable Phase 1 (brief → artwork → text → QA → PNG/JPEG/WebP export, versions, Asset
   Library, standalone library), then brand kits / templates / PDF / print, then CMYK and infographics.

---

## 2. What already exists in CineForge and will be reused

| Existing component | Reuse in Poster & Banner Studio |
|---|---|
| Image generation (`app/images/service.py`, ComfyUI provider, SDXL + IPAdapter graph) | Artwork generation; reference images (product photo, logo as style reference) |
| Model registry (`model_registry.py`), per-shot model + quality profile, regeneration with model switching | Per-design model choice, regenerate / switch model with each model's own settings |
| ComfyUI cache isolation (`prepare_reference_graph`) | Unchanged — every artwork request goes through the same provider |
| GPU coordinator (`app/ai/gpu.py`, `GPU_LOCK`) | Artwork and upscaling run as the GPU "image" owner; no new GPU path |
| Technical integrity checks (`app/images/validation.py`) | Same checks on every generated artwork before it can be used |
| Approval model (candidate → approved, SHA-256 bound) | Human review and approval of each design version; generation never approves |
| Deterministic text rendering (`app/images/text_cards.py`, Phase 7: "diffusion models cannot spell") | Proves the principle; the new renderer replaces Pillow drawing with SVG + resvg for complex scripts |
| Ollama / Qwen3 14B bounded-JSON generation (AI Director, screenplay) | Natural-language request → structured design brief, with the "no invented facts" rule |
| Qwen2.5-VL (reference checks) | Optional visual QA: "is there unwanted text or a watermark in the artwork?" |
| Asset Library (`assets` table) | Project-integrated designs are stored as assets (kind `image`, category `design`) |
| Storage root, backups, relocation, clean-up | Design library lives under the storage root; included in studio backups |
| Theme tokens, Tutorial framework, document export | UI styling, a Poster & Banner learning module, docs |
| Fonts bundled offline (DM Sans, Space Grotesk — OFL) | Starting font set; more OFL fonts added (§6) |

Nothing here needs a second image engine.

## 3. New components

| Component | Purpose | Notes |
|---|---|---|
| `app/design/` backend module | designs, versions, templates, brand kits, presets, brief, QA, export | new router `/api/design/...` |
| Database migration 0017 (additive) | `design_documents`, `design_versions`, `design_templates`, `brand_kits` (+ `brand_assets`) | No change to existing tables; artwork files remain `assets` rows when attached to a project, files in the design library otherwise |
| Design document schema (JSON) | canvas size, DPI, bleed, safe margins, layers (artwork image, text, shape, logo, icon, group), z-order, transforms, opacity, fonts | single source for editor, renderer, QA and versions |
| Brief generator | NL request → brief fields (purpose, audience, subject, key message, headline, supporting text, CTA, style, palette, typography, layout, language) | Qwen3 bounded JSON; leaves dates, prices, addresses, contacts empty unless the user typed them |
| Artwork prompt builder | brief + style + layout → SDXL prompt with an explicit text-free instruction and composition space for the text | "negative: text, letters, watermark" + composition hints; QA checks the result |
| Editor (React, SVG) | select, move, resize, rotate, align, layer order, crop, opacity, text editing with font/size/weight/spacing/line height/colour/shadow/outline | own code; optional small MIT helper for transform handles (**to verify** licence) |
| Export renderer | SVG → PNG/JPEG/WebP via resvg; PDF (§7) | resvg CLI/library run locally by the backend (**to verify** packaging choice) |
| Upscaler | HD / Super HD / Ultra HD artwork | Real-ESRGAN x4plus through ComfyUI's built-in upscale-model nodes (**to verify** node availability in the installed ComfyUI) |
| Design QA | text clipping, overlap, contrast (WCAG ratio of text vs the pixels under it), margins/bleed, effective DPI of raster layers, aspect ratio, missing required text, font coverage of the text's characters, logo distortion (aspect change), export verification | warnings + suggested fixes; never auto-approves |
| Presets registry (`config/design_presets.json`) | print, digital, banner and social sizes | editable JSON, so platform changes are a data update |

## 4. Quality levels and actual pixel dimensions

SDXL (Juggernaut XL, RealVisXL V5.0) generates about one megapixel natively. Image Studio's measured cost on the RTX
3060: 33.7–43.1 s per image (Juggernaut XL) and 59.4–71.4 s (RealVisXL V5.0) at 1344×768 with references
(`docs/release/MULTI_MODEL_IMAGE_GENERATION.md`).

| Level | Artwork pixels (example 2:3 portrait) | How it is made | Shown to the user as |
|---|---|---|---|
| SD | 832 × 1248 (~1.0 MP; nearest SDXL size for the ratio) | native generation | "generated at 832×1248" |
| HD | 1664 × 2496 (~4.2 MP) | native → Real-ESRGAN ×4 → downscale to 2× | "upscaled 2× with Real-ESRGAN x4plus" |
| Super HD | 2496 × 3744 (~9.3 MP) | native → Real-ESRGAN ×4 → 3× | "upscaled 3×" |
| Ultra HD | 3328 × 4992 (~16.6 MP) | native → Real-ESRGAN ×4 | "upscaled 4×" — the maximum supported |
| Custom | any width × height up to the Ultra HD pixel count | as above, nearest ratio | requested vs actual shown |

- Every export records **requested size, actual size, upscaling method, file size, generation time, model,
  quality profile**.
- An upscaler sharpens and invents texture; it does **not** generate new design content. The UI says "upscaled", never
  "generated at". An optional diffusion refine pass (img2img on tiles) is a later step, **only after VRAM and time are
  measured on the RTX 3060**. Until then it is not offered.
- Text, shapes and logos (vector) are rendered at the final output size, so they are sharp at every level.

## 5. Formats and print

Presets are stored in `config/design_presets.json` and editable.

| Group | Presets (initial) |
|---|---|
| Print (ISO 216) | A4 210×297 mm, A3, A2, A1, A0, custom mm; DPI 150 / 300 (A4 @300 dpi = 2480×3508 px; A0 @300 dpi = 9933×14043 px) |
| Digital posters | portrait 2:3, 3:4, 4:5; landscape 3:2, 16:9; square; custom ratio |
| Banners | horizontal, vertical, wide, exhibition, roll-up (e.g. 850×2000 mm), stage backdrop, website, email |
| Social media | Instagram post / story, Facebook post, LinkedIn post, YouTube thumbnail, YouTube channel art — values kept in the JSON, labelled "check the platform's current specification" |

Print rules:
- **Bleed** and **safe margin** per preset (default 3 mm bleed, 5 mm safe area), drawn as guides in the editor; QA
  warns when text enters the bleed or crosses the safe margin.
- **Effective resolution** of the artwork is computed: an Ultra HD artwork (3328 px wide) over an A1 sheet (594 mm) is
  about 142 dpi. QA reports this. CineForge never claims "print quality" from pixel counts alone.
- **Crop marks** and **print-ready PDF**: Phase 2 (§7). **CMYK**: Phase 3, only with an ICC-managed conversion (Pillow
  ImageCms / LittleCMS) and a named press profile. Until then exports are RGB and labelled "screen / RGB".
- Screen-ready and print-ready exports are labelled differently in the export dialog and the file metadata.

## 6. Typography and languages

- Text is never part of the generated artwork. Exact user wording is stored in the text layer and rendered as typed.
- **Shaping** for Indian scripts needs a real shaping engine:
  - the WebView (Chromium) shapes Devanagari and Gujarati correctly for the editor view;
  - for export, resvg uses rustybuzz (a HarfBuzz port);
  - Pillow's complex-script layout (libraqm) needs FriBiDi installed separately on Windows, according to Pillow's own
    documentation, so the existing Pillow text-card renderer is not relied on for Indian scripts.
  - **To verify:** render a fixed Hindi and Gujarati test set with resvg and compare it with the WebView, glyph cluster
    by glyph cluster.
- **Fonts:** keep DM Sans and Space Grotesk, and add OFL-licensed families with Indic coverage (e.g. Noto Sans/Serif
  Devanagari and Gujarati). Licences are checked per family; OFL allows embedding. Windows system fonts can be offered
  for on-screen use, but they are not embedded in exports unless their embedding permission allows it.
- **Font coverage check:** every character of every text layer is checked against the selected font. Missing glyphs
  give a warning naming the characters and suggesting a font that covers them. There is no silent substitution.
- Supported controls: family, size, weight, alignment, letter spacing, line height, colour, shadow, outline, position,
  rotation, hierarchy (headline / subheading / body / CTA / disclaimer roles).

## 7. Export formats

| Format | Phase | How |
|---|---|---|
| PNG, JPEG, WebP | 1 | resvg rasterises the design SVG at full size; JPEG/WebP encoded with Pillow |
| Layered project file (`.cfdesign` = JSON + assets in a zip) | 1 | re-openable in CineForge |
| PDF (screen) | 2 | the raster from resvg embedded in a PDF (ReportLab, already a dependency) |
| Print-ready PDF (vector text, bleed, crop marks) | 2 | **to verify:** a renderer that keeps text as text with correct Indic shaping (candidates: ReportLab shaping support, svg2pdf). If neither is reliable for complex scripts, those languages are exported with text rasterised at 300 dpi, and the PDF says so |
| CMYK PDF/TIFF | 3 | ICC conversion with a named profile; soft-proof preview |

The **original artwork** and the **final composed design** are stored separately. Metadata in every export (PNG text
chunks / PDF info): dimensions, DPI, model, seed, settings, creation date, version, format.

## 8. Competitive and open-source assessment

| Project | What it is | Licence / terms | Local on Windows | Fit for CineForge |
|---|---|---|---|---|
| Polotno SDK | complete embeddable design editor (built on Konva) | commercial; self-serve licence listed at $899/month | yes (web) | **No** — licence cost, and it is a product of its own |
| Fabric.js | canvas object model, text editing, JSON/SVG in and out | MIT | yes | Possible base for the editor. The editor UI, templates, fonts and export would still need to be built |
| Konva | 2D canvas framework (shapes, layers, transformers) | MIT | yes | Same as Fabric; canvas exports are limited by browser canvas size |
| TOAST UI Image Editor | image editor component | MIT; repository archived (Sept 2026) | yes | **No** — unmaintained |
| Penpot | full open-source design platform | MPL-2.0; self-hosting needs a Linux server and Docker | not as an embedded desktop component | **No** for embedding; a reference for design-token and SVG ideas |
| resvg | SVG renderer with text shaping (rustybuzz) | Apache-2.0 OR MIT (current versions) | yes, single binary/library | **Yes** — export renderer (§3) |
| Pillow (+ libraqm) | raster imaging, existing dependency | HPND (Pillow); complex text layout needs FriBiDi on Windows | yes | Yes for raster encoding and QA measurements; not for Indic text |
| Real-ESRGAN (x4plus weights) | image super-resolution | BSD-3-Clause (code and released weights) | yes (via ComfyUI core nodes) | **Yes** — HD / Super HD / Ultra HD |
| ComfyUI_UltimateSDUpscale | tiled diffusion upscaling node | GPL-3.0 (custom node; like IPAdapter Plus, installed by the user, not redistributed) | yes | Later, optional refine pass — after VRAM tests |
| ComfyUI-TiledDiffusion | tiled diffusion / large images | key parts under CC BY-NC-SA 4.0 | yes | **No** — non-commercial terms |
| PosterCraft (MeiGen-AI) | poster generation model with text rendering | built on FLUX.1-dev; weights under the FLUX.1-dev non-commercial licence; repository licence not stated | needs far more VRAM than 12 GB without quantisation | **No** — non-commercial, and conflicts with the deterministic-text principle |
| CreatiPoster | layered, editable poster generation (research) | **not verified** | not assessed | Research reference only, until its licence is verified |
| PosterLLaVA, PosterVerse | layout / poster research code | **not verified** | not assessed | Research reference only |

Recommendation: **build CineForge's own lightweight workspace** on its SVG design document, reusing the Image
Studio engine, with resvg for export and Real-ESRGAN for upscaling. Fabric.js or Konva remain fallbacks if
hand-written SVG interaction proves too slow. Nothing is copied or bundled before its licence and security review.

## 9. Storage

| Item | Default location (under the storage root) | Configurable | Backed up | Size guide |
|---|---|---|---|---|
| Design library (documents, versions) | `data\design\library` | yes (new "Design library" location) | yes | JSON: KB per version |
| Generated artwork (originals) | `data\design\artwork` (standalone) or the project's image folder (project mode) | yes | yes | SD ~1–2 MB PNG; Ultra HD ~25–40 MB PNG (**to measure**) |
| Exports | user-chosen folder per export; default `data\design\exports` | yes | exports in the default folder only | depends on format |
| Templates, brand kits, logos | `data\design\templates`, `data\design\brands` | yes | yes | small |
| Temporary renders | `temp\design` (cleaned like other temp files) | follows temp | no | up to a few hundred MB during Ultra HD / A0 renders |

No hard-coded drive paths and no automatic relocation of existing files: new locations default under the existing
storage root, and the user can change them in Settings → Storage locations.

## 10. GPU and performance

- Artwork generation uses the existing pipeline at native size. Measured: about 11.5 GB peak card memory with
  references on the RTX 3060 (Image Studio measurements). The design studio adds no new resident model.
- Real-ESRGAN x4plus is a small model (about 67 MB of weights). It is run tiled through ComfyUI, under the same GPU
  owner, immediately after generation. **To measure:** VRAM and time for HD / Super HD / Ultra HD on the RTX 3060
  before those levels are enabled.
- Export rendering (resvg) and QA run on the CPU. A0 at 300 dpi is about 139 MP (about 560 MB RGBA in memory) — the
  export dialog warns and offers 150 dpi for very large formats.
- CPU-only machines (Standard Mode): editing, text, templates, brand kits and export work; artwork generation and AI
  upscaling need GPU Production Mode. Users can still place their own images.

## 11. Phases and estimated complexity

| Phase | Scope | Complexity |
|---|---|---|
| 0 — verification (before coding) | resvg Indic shaping vs WebView; Real-ESRGAN in the installed ComfyUI and its VRAM/time at each level; font licences; PDF text option | small — a few live tests |
| 1 — core studio | sidebar entry; standalone + project mode; NL brief → editable brief; categories (25 + custom); presets; SD/HD; model choice, regenerate, switch model; text-free artwork; SVG editor (text, image, shape, logo layers, align, order, crop, opacity); QA; versions + compare/restore; PNG/JPEG/WebP + `.cfdesign`; Asset Library; approval; tutorial module; docs | **large** — the biggest single feature after the film pipeline |
| 2 — production features | brand kits (multiple), templates + saved layouts, Super HD / Ultra HD, PDF and print-ready PDF (bleed, crop marks), multilingual fonts, icon set, style library previews | medium–large |
| 3 — advanced | CMYK with ICC profiles and soft-proof; infographic blocks (charts reusing the tutorial's SVG chart code); optional diffusion refine pass | medium |

Acceptance (§18 of the requirement) runs in a separate test workspace and never inside a user's existing project. Version stays 1.0.0.
The migration is additive.

## 12. Decisions needed

1. Approve the architecture (own SVG workspace + resvg export + Real-ESRGAN), or name a different editor base.
2. Approve Phase 0 → Phase 1 scope as the first delivery.
3. Order of work: the glassmorphism / About / documentation task from 11 Dec is still pending (only its audit was
   done; nothing was changed). Should it be completed first, or Poster & Banner Studio Phase 1 first?

## Sources

- Polotno pricing and licence: getapp.com/all-software/a/polotno; npmjs.org/package/polotno; img.ly comparison table (Fabric.js MIT, Konva MIT, Polotno commercial)
- TOAST UI archived: polotno.com/sdk/product/compare/polotno-sdk-vs-toast-ui
- Penpot: github.com/penpot/penpot; penpot.app/pricing/self-host; digitalpublicgoods.net/r/penpot (MPL-2.0)
- resvg: github.com/linebender/resvg (Apache-2.0 OR MIT), docs.rs/crate/resvg (rustybuzz)
- Pillow / libraqm: pillow.readthedocs.io (installation, building from source)
- Real-ESRGAN: github.com/xinntao/Real-ESRGAN; licence notes on huggingface.co model cards (BSD-3-Clause)
- ComfyUI_UltimateSDUpscale: github.com/ssitu/ComfyUI_UltimateSDUpscale (GPL-3.0)
- ComfyUI-TiledDiffusion: github.com/shiimizu/ComfyUI-TiledDiffusion (CC BY-NC-SA 4.0 parts)
- PosterCraft: arxiv.org/abs/2506.10741; huggingface.co/PosterCraft (FLUX.1-dev non-commercial licence)
- CreatiPoster: arxiv.org/abs/2506.10890; PosterVerse: arxiv.org/html/2601.03993
- Konva export: konvajs.org/docs/data_and_serialization/High-Quality-Export.html
