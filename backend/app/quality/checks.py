"""Phase 11.8: yes/no quality checks on what the AI wrote (Director, screenplay, storyboard).

Each check is deterministic and answers one question with yes or no, so a prompt change can be scored by how many
checks pass. Used in three places:
  * storyboard validation (B-31: a shot described as a transition is flagged),
  * GET /api/projects/{id}/quality-checks and the acceptance runner,
  * tools/prompt_tuning (the overnight loop that proposes extra prompt rules; a person decides whether to use them).
"""

import re

PRESENTATIONS = ("man", "woman", "boy", "girl", "non_human", "other")

# B-31: transitions and screen effects are not pictures an image model can draw
_EFFECT = re.compile(
    r"\b(fade[sd]?|fading|dissolve[sd]?|dissolving|cross-?fade[sd]?|cuts? (?:to|away)|smash cut|match cut|wipe[sd]?|"
    r"transition(?:s|ing)?|iris (?:in|out)|blackout|goes (?:to )?black|turns black|to black|black screen|"
    r"screen (?:goes|turns|is|fades)|end credits|title card|fade (?:in|out))\b", re.IGNORECASE)
_FILLER = re.compile(r"\b(the|a|an|screen|scene|image|picture|frame|slowly|then|and|to|into|from|of|on|in|out|"
                     r"next|white|black|shot|quickly|gently|as|it|we)\b", re.IGNORECASE)


def not_a_picture(description: str) -> str | None:
    """The effect word when a shot describes a transition or screen effect instead of something visible."""
    text = (description or "").strip()
    hit = _EFFECT.search(text)
    if not hit:
        return None
    rest = _FILLER.sub(" ", _EFFECT.sub(" ", text))
    words = re.findall(r"[a-zA-Z]{3,}", rest)
    return hit.group(0) if len(words) < 4 else None     # a real picture with a fade mentioned is fine


def identity_problems(identities: list[dict]) -> list[str]:
    """Characters without a fixed presentation (man/woman/...) and age: images and voices then guess."""
    out = []
    for i in identities:
        if i.get("kind") != "character":
            continue
        attrs = i.get("attributes") or i
        if (attrs.get("presentation") or "") not in PRESENTATIONS:
            out.append(f"{i.get('name')}: no presentation (man, woman, boy, girl, non_human or other)")
        if attrs.get("presentation") not in ("non_human", "other") and not (attrs.get("age") or "").strip():
            out.append(f"{i.get('name')}: no age")
    return out


def shot_problems(scenes: list[dict]) -> list[str]:
    out = []
    for scene in scenes:
        for n, shot in enumerate(scene.get("shots") or [], 1):
            if shot.get("shot_type") == "text_card":
                continue
            effect = not_a_picture(shot.get("description", ""))
            if effect:
                out.append(f"scene {scene.get('number')} shot {n}: '{shot.get('description', '')[:80]}' is a "
                           f"transition ('{effect}'), not a picture")
    return out


def dialogue_problems(coverage: dict | None) -> list[str]:
    if not coverage:
        return []
    return [f"{line.get('line_key')}: {line.get('speaker')} - no shot can carry this line ({line.get('reason')})"
            for line in coverage.get("lines") or [] if line.get("mode") == "lipsync" and not line.get("shot_id")]


def score(results: list[dict]) -> float:
    return round(sum(1 for r in results if r["passed"]) / len(results), 3) if results else 1.0


def as_checks(identities: list[dict], scenes: list[dict], coverage: dict | None) -> list[dict]:
    rows = [("every character has a presentation and an age", identity_problems(identities)),
            ("every shot describes a picture, not a transition", shot_problems(scenes))]
    if coverage is not None:
        rows.append(("every spoken line can be shown on a shot of its speaker", dialogue_problems(coverage)))
    return [{"check": name, "passed": not problems, "problems": problems[:20]} for name, problems in rows]


def project_report(db, project) -> dict:
    """The checks for a project's latest storyboard (and dialogue coverage for animated films)."""
    from app.storyboard import service as storyboard

    identities = [{"kind": i.kind, "name": i.name, "attributes": i.attributes or {}}
                  for i in storyboard.identities(db, project.id)]
    sb = storyboard._latest(db, project.id)
    scenes = [{"number": s.number, "shots": s.shots or []} for s in (sb.scenes if sb else [])]
    coverage = None
    try:
        from app.video.dialogue import coverage as dialogue_coverage, is_animated
        if is_animated(db, project):
            coverage = dialogue_coverage(db, project)
    except Exception:          # no screenplay/storyboard yet: dialogue coverage is not applicable
        coverage = None
    results = as_checks(identities, scenes, coverage)
    return {"checks": results, "score": score(results), "storyboard_version": sb.version if sb else None}
