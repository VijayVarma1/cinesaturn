# Poster & Banner Studio (topics 1–15)

<!-- Generated from frontend/src/tutorial/content.json by scripts/release/export_tutorial_docs.py. Do not edit by hand. -->

Posters, banners and social designs: brief, artwork, multilingual text, checks, versions and export.

[← Tutorial contents](README.md)

<a id="lesson-ps01-open"></a>

## 58. Topic 1 — Opening Poster & Banner Studio

*About 2 minutes.* Module: **Poster & Banner Studio**. Find the studio and understand standalone versus project designs.

### 58.1 Open it

Click Poster & Banner Studio in the sidebar (between Editing Studio and Asset Library).

It works without any project. To use a design in a film, training or LFI project, choose that project when creating the design, or later in the editor's toolbar.

**You should see:** The design list, or “No designs yet”.

*Next:* open **Poster & Banner Studio** in the app.

### 58.2 Why it matters

Every design lives in its own folder under your storage root (data\design\design_<number>), so it is backed up with the studio and never mixed into another project's files.

<a id="lesson-ps02-brief"></a>

## 59. Topic 2 — Creating a design brief

*About 5 minutes.* Module: **Poster & Banner Studio**. Turn a plain request into a structured brief without invented facts.

### 59.1 Write the request

In the Brief tab describe what the poster is for, who reads it and what it must say. Put exact wording in quotes; give dates, venue, prices and contacts yourself.

Choose the poster language, then Draft brief with AI (the local text model, Qwen3 14B by default) — or Write it myself to fill the fields by hand.

> **In "The Lighthouse at Dawn":** “Hindi and English poster for Safety Week, 15/12/2026, plant canteen. Headline “सुरक्षा पहले”.”

### 59.2 The fact guard

Any date, number, price, phone, e-mail or web address in the AI's brief must appear in your request. Anything else is removed and listed under “Removed (not in your request)”. The AI never invents details for you.

Edit any field, then Save brief or Accept and lay out.

### 59.3 Common errors

“The text model is not available”: Ollama is not running — use Write it myself.

A detail you need was removed: add it to your request (or type it into the field yourself).

*Next:* read [ComfyUI offline or failed](05-trouble.md#lesson-t-comfyui).

<a id="lesson-ps03-category"></a>

## 60. Topic 3 — Selecting a design category

*About 2 minutes.* Module: **Poster & Banner Studio**. Categories organise designs and set sensible defaults.

### 60.1 Choose one

New design → Category: 29 categories from event, safety, training and product promotion to festival greetings, recruitment, real estate, restaurant, travel, charity, infographic, website banners and social posts, plus Custom.

The category is shown in the list and sent to the brief writer; you can change it later.

<a id="lesson-ps04-size"></a>

## 61. Topic 4 — Selecting output dimensions

*About 5 minutes.* Module: **Poster & Banner Studio**. Pick a print, digital, banner or social size — and understand print versus digital.

### 61.1 Formats

Print: A4, A3 (portrait/landscape), A2, A1, A0 with DPI, 3 mm bleed and a safe margin.

Digital posters (2:3, 3:4, 4:5, 3:2, 16:9 Full HD and 4K, square), banners (3:1, 4:1, 1:3, roll-up 850 × 2000 mm, exhibition and stage backdrops, website hero, e-mail header) and social sizes (Instagram, WhatsApp/Instagram story, Facebook, LinkedIn, YouTube, X).

Or Custom pixel size (16–20 000 px per side).

### 61.2 Print versus digital

Print sizes are millimetres at a DPI: A4 at 300 dpi is 2480 × 3508 px plus bleed. The red dashed guide is the trim line (bleed is cut off), the green one the safe margin for important text.

Digital sizes are pixels; colours are sRGB for screens. Exports are RGB — CMYK conversion for presses is not part of this version, so ask your printer to convert, or proof a print first.

Social sizes are what each platform documented when the list was written; check the platform's current size before publishing. You can add or change sizes in design_presets.json in the config folder.

<a id="lesson-ps05-quality"></a>

## 62. Topic 5 — Choosing SD, HD, Super HD or Ultra HD

*About 5 minutes.* Module: **Poster & Banner Studio**. What each quality level really produces on an RTX 3060.

### 62.1 The levels

SD: the artwork is generated at the model's native size, about 1 megapixel (for a 2:3 poster 832 × 1216 px).

HD, Super HD and Ultra HD: the same artwork is upscaled 2×, 3× or 4× with Real-ESRGAN x4plus (BSD-3-Clause). Upscaling sharpens edges; it does not invent new detail, and the result says “upscaled”, never “generated at”.

Text and shapes are vector: they are sharp at every size whatever the level.

**Artwork time on the RTX 3060 (Phase 0 measurement)** (seconds)

| | Seconds |
|---|---|
| Generate artwork | 77.1 |
| 4× upscale | 14.3 |

*Conditions:* One 832 × 1248 Juggernaut XL artwork (30 steps, includes loading the model), then a Real-ESRGAN x4plus upscale to 3328 × 4992; 15 Dec 2026.  
*Measured data:* `backend/data/test_output/backend/data/test_output/poster_phase0/report.json`

### 62.2 Hardware limits

Measured on the RTX 3060 12 GB: a 832 × 1248 artwork took 77 s including model loading (peak 11.4 GB card memory); the 4× upscale to 3328 × 4992 took 14 s (peak 8.6 GB). Ultra HD is the maximum.

Very large prints (A0 at 300 dpi) are refused above 200 megapixels — choose a lower DPI. Checks report the effective DPI of the artwork on the page.

<a id="lesson-ps06-model"></a>

## 63. Topic 6 — Selecting an image model

*About 3 minutes.* Module: **Poster & Banner Studio**. Use any image model that is Ready in Settings.

### 63.1 Choose

Artwork tab → Image model lists the models Settings → Image models marks Ready (for example Juggernaut XL, RealVisXL V5.0). Profile: Standard, GPU production or High quality, as in Image Studio.

Each artwork records the model, settings, seed and timings, so you can regenerate the same picture or switch model and compare.

*Next:* read [Image models: discovery, validation and the default](04-system.md#lesson-sys-models).

<a id="lesson-ps07-artwork"></a>

## 64. Topic 7 — Generating artwork

*About 5 minutes.* Module: **Poster & Banner Studio**. Generate a text-free background picture, or use your own.

### 64.1 Generate

Leave the picture description empty to use the brief's “Picture (no text in it)”, or write your own. “Avoid” adds to the built-in list (text, letters, logos, watermarks…).

Generate artwork queues one job; it waits for the GPU, generates, upscales if needed and checks the file. Use in design puts it behind the text, or replaces the current artwork without touching the text.

**Poster & Banner Studio pipeline**

```mermaid
flowchart TD
    R[Your request] --> B["Brief<br/>(AI organises, fact guard)"]
    B --> P[Picture description<br/>no text]
    P --> G["Image model in ComfyUI<br/>(GPU, Image Studio engine)"]
    G --> U{Quality level}
    U -->|SD| A[Artwork]
    U -->|HD / Super HD / Ultra HD| E[Real-ESRGAN x4plus] --> A
    B --> T["Text layers<br/>HarfBuzz shaping, OFL fonts"]
    A --> S[Design document]
    T --> S
    S --> Q[Checks] --> V[Versions and approval] --> X["Export PNG / JPEG / WebP / PDF"]
    X --> L[Asset Library]
```

*Artwork comes from the Image Studio engine without text; words are drawn by Cinesaturn from bundled fonts. The editor preview and every export use the same SVG.*

### 64.2 Your own picture or logo

Use my picture or Add logo (PNG, JPEG, WebP up to 40 MB). Files stay in the design's folder and are never uploaded anywhere.

### 64.3 Common errors

“Real-ESRGAN x4plus is not installed”: put RealESRGAN_x4plus.pth in ai-engine\models\upscale_models and restart ComfyUI, or choose SD.

Letters painted into the picture: regenerate (another seed) — Checks reminds you to look.

*Next:* read [ComfyUI offline or failed](05-trouble.md#lesson-t-comfyui); read [Not enough GPU memory](05-trouble.md#lesson-t-vram).

<a id="lesson-ps08-text"></a>

## 65. Topic 8 — Adding and editing text

*About 5 minutes.* Module: **Poster & Banner Studio**. Exact, multilingual typography.

### 65.1 Edit

Accept and lay out creates the headline, subheading, details, call to action and contact as text layers. Layers → Text adds another.

Properties: text, role, font (Poppins, Noto Sans, Noto Serif, Bebas Neue, Anton — all SIL Open Font Licence), weight, size, line height, letter spacing, alignment, colour, shadow and outline.

### 65.2 Indian languages

Text is shaped with HarfBuzz, so conjuncts and matras are correct. If a font has no letters for a script, a matching Noto font draws them and a note says so; characters no font has are listed as an error, never silently dropped.

A red dashed box means the text does not fit: enlarge the box, shorten the text or use Fit box to text.

<a id="lesson-ps09-brand"></a>

## 66. Topic 9 — Applying brand kits

*About 3 minutes.* Module: **Poster & Banner Studio**. What is available today for consistent branding.

### 66.1 Today

Brand kits (saved logos, colours and fonts applied in one click) are planned for the next phase and are not in this version.

Meanwhile: add your logo with Add logo (it is never inserted automatically), set colours and fonts on the text layers, and duplicate an approved design to reuse its look.

<a id="lesson-ps10-layers"></a>

## 67. Topic 10 — Editing layers

*About 4 minutes.* Module: **Poster & Banner Studio**. Move, resize, order, lock and hide.

### 67.1 On the canvas

Click a layer to select it, drag to move, drag the corner handle to resize. Locked layers (the artwork by default) can be selected but not moved.

### 67.2 In the Layers tab

Top of the list is in front. Show/hide, lock, bring forward, send back, duplicate and delete. Panel and Gradient add shapes that make text readable over busy pictures.

Changes save automatically to the working copy (“saved” in the toolbar).

<a id="lesson-ps11-checks"></a>

## 68. Topic 11 — Running quality checks

*About 4 minutes.* Module: **Poster & Banner Studio**. Find problems before anyone else does.

### 68.1 What is checked

Text overflow and clipping, missing letters, text in the bleed or outside the safe margin, overlapping text, contrast measured from the rendered pixels (WCAG 3:1 for large and 4.5:1 for small text), effective DPI on print formats, stretched images, required text that is empty, and a reminder to look at generated artwork for stray letters.

Each finding has a suggested fix and Select layer. Checks never change or approve anything.

<a id="lesson-ps12-versions"></a>

## 69. Topic 12 — Comparing versions

*About 4 minutes.* Module: **Poster & Banner Studio**. Save, review, approve, compare and restore.

### 69.1 Versions

Save version stores a numbered snapshot with its preview and check results. Approve, Reject or Reopen it; a version with check errors needs your confirmation that you checked them.

Tick two versions and Compare lists what changed per layer. Restore copies a version back into the working copy; no version is ever overwritten.

<a id="lesson-ps13-export"></a>

## 70. Topic 13 — Exporting

*About 4 minutes.* Module: **Poster & Banner Studio**. PNG, JPEG, WebP or PDF with metadata.

### 70.1 Export

Choose format, the version (or the working copy) and size (¼×, ½×, full, 2×). JPEG and WebP have a quality setting.

Every export is opened again to verify it, and records size, DPI, render time, the version and the artwork used. PNG and JPEG carry this in their metadata; PDF is one page at the design's size with the rendered image.

### 70.2 Common errors

“… megapixels; the limit is 200”: choose a lower DPI or a smaller size.

Colours look different in print: exports are sRGB; ask the printer for a proof.

<a id="lesson-ps14-assets"></a>

## 71. Topic 14 — Saving to the Asset Library

*About 2 minutes.* Module: **Poster & Banner Studio**. Use a design in a project.

### 71.1 Add

With the design linked to a project, tick “Add to … Asset Library” when exporting, or use Add to Asset Library on an existing export. The file is copied into the project's assets as a candidate and reviewed there like any other image.

*Next:* open **Asset Library** in the app.

<a id="lesson-ps15-reuse"></a>

## 72. Topic 15 — Reusing designs in other workflows

*About 3 minutes.* Module: **Poster & Banner Studio**. One studio for every workflow.

### 72.1 Across workflows

The studio is shared by all eight workflows — film, training, safety, LFI and the rest. Link a design to any project, or keep it standalone.

Approved exports in a project's Asset Library can be used wherever that project uses images (for example a title card or a cover).

*Next:* read [Poster & Banner Studio — posters, banners and social designs](03-pane.md#lesson-posters); read [Module 15 — Asset Library](02-path.md#lesson-m15-assets).
