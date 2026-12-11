"""
Failure-aware regeneration (image-quality transformation, Dec 2026).

The reviewer says *what* is wrong with an image; only the parameters related to that failure change, within
calibrated limits, and the change is recorded with the new version. The old image, its prompt and its metadata stay
untouched in history, and other shots are never affected. Every regeneration also gets a new seed - never a blind
identical retry - and the reference cache of ComfyUI is reset by the provider whenever the reference graph changes.

Limits come from the RTX 3060 calibration (docs/release/IMAGE_QUALITY_CALIBRATION.md): reference weights above ~0.9
copy the reference image into the frame; CFG below 3.5 washes out, above 6 over-saturates Juggernaut XL.
"""
from __future__ import annotations

REASONS = {
    "corrupted": "Corrupted / noise / broken image",
    "anatomy": "Distorted face, hands or body",
    "identity": "A person, place or prop does not match its reference",
    "composition": "Wrong framing or layout",
    "lighting": "Wrong lighting or mood",
    "other": "Something else (new seed only)",
}

WEIGHT_STEP, WEIGHT_MAX, WEIGHT_MIN = 0.1, 0.9, 0.2
STEPS_MAX, CFG_MIN = 40, 3.5


def plan(reason: str, settings: dict, references: list[dict], identity: str | None = None) -> tuple[dict, list[dict], list[str]]:
    """Adjusted (settings, references, notes) for a regeneration. Inputs are not modified."""
    if reason not in REASONS:
        raise ValueError(f"Unknown regeneration reason: {reason}")
    settings = dict(settings)
    refs = [dict(r) for r in references]
    notes: list[str] = []
    if reason == "corrupted":
        notes.append("New seed; ComfyUI's cache is reset before the image (the cause of corrupted images).")
    elif reason == "anatomy":
        steps = int(settings.get("steps", 30))
        if steps < STEPS_MAX:
            settings["steps"] = min(STEPS_MAX, steps + 6)
            notes.append(f"Sampling steps {steps} → {settings['steps']} for finer detail.")
        cfg = float(settings.get("cfg", 4.5))
        if cfg > CFG_MIN:
            settings["cfg"] = round(max(CFG_MIN, cfg - 0.5), 2)
            notes.append(f"CFG {cfg} → {settings['cfg']} (less over-driven shapes).")
        for r in refs:
            if r.get("adapter") != "face" and r.get("kind") == "location" and r["weight"] > WEIGHT_MIN:
                old, r["weight"] = r["weight"], round(max(WEIGHT_MIN, r["weight"] - WEIGHT_STEP), 2)
                notes.append(f"{r['name']} reference {old} → {r['weight']} (less texture pressed onto people).")
    elif reason == "identity":
        targets = [r for r in refs if identity is None or r["name"] == identity]
        if identity is not None and not targets:
            raise ValueError(f"{identity} is not a reference of this image.")
        for r in targets:
            old = r["weight"]
            r["weight"] = round(min(WEIGHT_MAX, old + WEIGHT_STEP), 2)
            if r.get("adapter") == "face" and float(r.get("start_at", 0.3)) > 0.15:
                r["start_at"] = round(float(r.get("start_at", 0.3)) - 0.1, 2)
                notes.append(f"{r['name']} face applied from {r['start_at']} of the steps (earlier).")
            notes.append(f"{r['name']} reference {old} → {r['weight']}" + (" (at the limit)" if old >= WEIGHT_MAX else "") + ".")
    elif reason == "composition":
        for r in refs:
            if r.get("kind") == "location" and r["weight"] > WEIGHT_MIN:
                old, r["weight"] = r["weight"], round(max(WEIGHT_MIN, r["weight"] - WEIGHT_STEP), 2)
                notes.append(f"{r['name']} reference {old} → {r['weight']} (frees the layout).")
        notes.append("New seed for a different composition.")
    elif reason == "lighting":
        notes.append("New seed; lighting follows the shot prompt.")
    else:
        notes.append("New seed only.")
    return settings, refs, notes
