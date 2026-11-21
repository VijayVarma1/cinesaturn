# Phase 7 — Workflow expansion (v0.13.0)

## Audit (start of phase)
- Registry: 3 JSON workflows (`ai_filmmaking` active, `industrial_safety_lfi` active, `product_explainer` *planned*).
  Each workflow already configured the shared engines through `brief_fields`, `director` and `storyboard` blocks;
  screenplay, audio, render and validation had no per-workflow configuration.
- Shared engines: AI Director → Screenplay → Storyboard (image spec v1.1) → Images (ComfyUI under the GPU
  coordinator) → Audio → Editing/timeline → Final render + production QA → Production management (stage sync).
- Gaps found: `video_generation` stage has no engine and blocked every workflow at 100 % (B-15); vertical/square
  frames were produced by centre-cropping 2.39:1 images, keeping 23–43 % of the frame (B-16).

## Design — workflows are configuration, engines are shared
No engine was copied. Every new workflow is a JSON definition that the shared engines read:

| Block | New in Phase 7 | Used by |
|---|---|---|
| `stages[].optional` | yes | stage service (`skipped`), stage sync, Stage pipeline UI |
| `storyboard.composition_guidance` | yes (per aspect, defaults for 16:9, 2.39:1, 4:3, 9:16, 1:1) | storyboard prompt + image spec |
| `screenplay.conventions` | yes | screenplay system prompt |
| `audio.narration_style / music_direction / require_subtitles` | yes | director prompt, final render (422 without subtitles) |
| `render.default_format / formats / default_profile / default_codec / default_subtitles` | yes | timeline default format, format whitelist, final-render defaults |
| `validation.min_film_seconds / max_film_seconds` | yes | timeline validation warnings |

## Workflows (8, all active)
| Workflow | Concept stage | Default frame | Notes |
|---|---|---|---|
| AI Filmmaking | concept | 16:9 | unchanged except `video_generation` optional |
| Industrial Safety LFI | (LFI chain) | 16:9 | unchanged except `video_generation` optional |
| Product Explainer 2.0 | key_messaging | brief (16:9/9:16/1:1) | call to action required; 15–180 s |
| Corporate Films | key_messaging | 16:9 | subtitles required; 30–600 s |
| Education & Training | learning_design (new catalogue stage) | 16:9 / 1:1 | subtitles required, burned by default; 60–1200 s |
| Documentaries | story_development | 16:9 | every generated image labelled *ILLUSTRATIVE — AI-GENERATED, NOT ARCHIVE FOOTAGE*; subtitles required; 120–3600 s |
| Marketing & Promotional | key_messaging | 9:16 (vertical_1080, burned subtitles) | 5–90 s |
| Creative Storytelling | story_development | 16:9 | 30–900 s |

Every new workflow has an `aspect_ratio` brief field; the brief's choice drives the storyboard, images, timeline
and final-render profile.

## Optional stages (B-15)
- New status `skipped`, allowed only for stages the workflow marks `optional`, only from not_started / in_progress
  / needs_revision, and only when earlier stages are done. It counts as done; it can be reopened.
- `video_generation` is optional in all eight workflows until a working image-to-video provider exists.
- Stage sync moves an optional stage without engine conditions to `skipped`.

## Native vertical and square images (B-16)
- Image spec **1.2** for 9:16 (768×1344) and 1:1 (1024×1024): the workflow's composition guidance is inserted after
  the camera line. 16:9 / 2.39:1 / 4:3 prompts are byte-for-byte unchanged (spec 1.1) — existing projects unaffected.
- The storyboard prompt tells the model the frame format so shots are planned for it, not cropped later.
- Timelines use `fill` framing automatically when every image already has the format's aspect (±5 %), so nothing is
  cropped; the final-render profile `auto` follows the timeline format (16:9→1080p, 9:16→vertical_1080, 1:1→square_1080).

## Text cards (found in the live run)
SDXL produced unreadable text on every `text_card` shot. New `app/images/text_cards.py` draws text cards with Pillow
at the shot's native size, using the storyboard's exact words (`on_screen_text`, else the quoted text of the
description). They are created as **candidate** images (`POST /api/projects/{id}/images/text-cards`, "Render text
cards" in Image Studio) and need human approval like any other image. "Generate missing" no longer sends
text-card shots to the diffusion model.

## Not done / limitations
- No image-to-video provider (video stays optional).
- Product appearance drifts between shots (the locked lamp identity was "chrome and white"; SDXL drew black task
  lamps). Needs a reference-image/IP-adapter path — backlog B-26.
- Text cards use a fixed neutral style; brand colours/logo arrive with the branding layer (B-21).
- No local music engine; music must be imported.
- Piper is not installed on the workstation; narration used Windows SAPI (B-17).
