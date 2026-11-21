# Sprint 4 — Storyboard & Shot Planning (v0.6.0)

Chain: Brief → AI Director → Plan → Screenplay → **Visual identities → Storyboard → image_spec** → (Sprint 5: images)
No images are generated in this sprint.

## Safeguards (enforced in code, not just prompts)
1. **Identity separate from prompts.** `visual_identities` hold one canonical look per character/location/prop.
   Shots may only *reference* locked identities (enum in the JSON schema sent to the model). The image prompt is
   assembled by code from the identity's `prompt_fragment` + camera + lighting + style. Locked identities are never
   overwritten by re-proposals; editing bumps `version`; a storyboard records identity versions and becomes stale if
   any changes.
2. **LFI factual integrity.** Workflow `storyboard.provenance` lists allowed types. LFI: `evidence_reference`,
   `verified_reconstruction`, `illustrative`. Non-evidence shots carry a mandatory `disclosure_label` in their
   image_spec ("ILLUSTRATIVE ONLY — NOT INCIDENT FOOTAGE"…). `evidence_reference` is a blocking error until evidence
   records exist (Sprint 9). LFI negative prompt excludes gore, injuries, photojournalism, identifiable people.
3. **Provider-independent hand-off.** Each shot yields `image_spec` v1.0: prompt, negative_prompt, width/height from
   the brief's aspect ratio (SDXL-friendly), deterministic seed from the shot id, identity refs+versions,
   reference_asset_ids, provenance, disclosure_label, on_screen_text. ComfyUI will consume it in Sprint 5.

## Workflow conventions (`storyboard` block in workflow JSON; defaults = fiction film)
- AI Filmmaking: cinematic coverage, 12 shot types incl. OTS/POV/aerial, `creative` provenance.
- Industrial Safety LFI: documentary reconstruction; diagram/insert/text_card shots; no aerial/OTS; generic roles in PPE.
- Product Explainer: presenter, screen_capture, text_card, product close-ups; only brief-stated features.

## Validation per scene
Blocking: shot type or provenance not allowed by the workflow; character/location without a locked identity;
evidence shot without evidence. Warnings (acknowledge to approve): duration ±25% of the screenplay scene estimate,
speaking character never on screen, duplicate descriptions, identical consecutive setups, first shot repeating the
previous scene's last, props without identity, missing location.

## Stage gates added
`characters_locations` → `identities_locked`; `storyboard` → `storyboard_approved`.

## Exports
`image-specs.json` (format `cineforge.image_generation_specs`) and `shot-list.csv`.

## Live verification (2026-11-21, Qwen3 14B)
| Step | Result |
|---|---|
| Identity proposal #1 | 26 s, 32.7 tok/s, 5 identities named exactly as the plan. Defect: character fragment included a setting ("standing in a control room") |
| Rule added: fragments must stand alone in any scene; name-prefixed; recurring props | |
| Identity proposal #2 | 51 s; character now person-only; 4 props; unlocked identities → v2. Remaining for human review: 2 props mention a room; one casing typo |
| Shot planning | Pending: requires an approved screenplay (v2 is still a draft with 2 warnings) and locked identities — human steps |

## Tests: 109 (was 101)
