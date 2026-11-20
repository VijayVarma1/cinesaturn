# Sprint 2 — Track C: AI Director (v0.4.0)

## Flow
Approved creative brief → **concepts** (2–5, draft) → person **selects** one → **production plan** (draft) → person **approves**.
Nothing the model writes becomes production material without a human action.

## Workflow-independent by configuration
Each workflow JSON may carry a `director` block:
```json
"director": { "enabled": true, "concept_stage": "story_development",
              "guidance": "...", "constraints": ["..."], "disabled_reason": "" }
```
- AI Filmmaking: enabled; gates `story_development` with `concept_selected` + `production_plan_approved`.
- Product Explainer (planned): enabled; gates `key_messaging`; may not invent product claims.
- **Industrial Safety LFI: disabled on purpose** until verified evidence exists (Sprint 9) — the director must
  not invent incident facts. Its guidance/constraints are already defined for when it is enabled.

## Integrity rules
- Outputs are versioned (`director_outputs`) and record the brief version they came from. Revising the brief marks
  them **stale**; a stale selection no longer satisfies the stage gate.
- Selecting a different concept supersedes any approved plan.
- While the concept stage is in review/approved the direction is **locked** (reopen the stage to change it).
- One director job per project at a time; jobs share the single-GPU lock.

## Model output is checked, not trusted
- JSON schema sent to Ollama (`format`), including an **enum of the workflow's real stage keys** for the plan.
- Pydantic validation with size limits; failures mark the job `invalid_output` with the reason.
- Deterministic plan checks (warnings shown in UI): scene total vs brief duration (±20%), stated total vs sum,
  scene numbering, unknown stages, characters used in scenes but not profiled.
- Truncated output (`done_reason: length`) fails clearly with a context-limit message instead of broken JSON.
- Concept "fit with the brief" is labelled as **AI self-assessment**.

## Metrics fix
Jobs now store `load_ms` (model load) and `generation_ms` (token generation). Tokens/s = completion tokens ÷ generation
time. The earlier 8.6 tok/s figure included model load time.

## API
`GET /api/projects/{id}/director` · `POST …/director/concepts {count, direction}` (202) ·
`POST …/director/concepts/{output_id}/select {concept_id}` · `POST …/director/plan {direction}` (202) ·
`POST …/director/plan/{output_id}/approve`

## Frontend
AI Director page is now project-based: brief summary → concept cards (select) → plan (scenes with timings, warnings,
characters, locations, audio, stage-by-stage objectives) → approve; live job progress with elapsed time; history.

## Tests: 84 (was 73)
Full flow, stage gating, locking, concept change supersedes plan, brief revision → stale, invalid model output,
computed plan warnings, truncation, LFI disabled, request validation, duration parsing.
