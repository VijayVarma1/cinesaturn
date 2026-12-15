"""
Image validation and approval integrity (image-quality transformation, Dec 2026).

Every generated image goes through these states. The backend enforces them; the UI only shows them:

    generated -> technically validated -> reference-consistency checked -> awaiting human review
              -> approved | rejected

1. Technical integrity (blocking). Measured from the file itself (app.images.integrity): the file decodes, has the
   size that was asked for, is not blank, and is not the fragmented colour noise of a corrupted generation. A failed
   technical check blocks approval - nobody can approve a broken file, and a stage can never be satisfied by one.
   "warning" means the measurements are in the range where corrupted and good images overlap: a person must look.
2. Reference consistency (advisory). The vision/embedding check of app.images.drift. Drift, contested, failed or
   interrupted checks are shown and must be acknowledged by a person who looked at the image before approving;
   they never approve or reject anything on their own.
3. Human review. Approval applies to this exact file (its sha256 is recorded); a regeneration is a new version.

Approvals made before this layer existed are never rewritten: they are reported as "approved before validation"
and the technical check is run for information only.
"""
from __future__ import annotations

from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app.core.config import DATA_DIR
from app.models.project import utc_now
from app.images.integrity import measure
from app.models.gpu_asset import Asset

VERSION = "1"

# Calibrated on real Cinesaturn output on the RTX 3060 (docs/release/IMAGE_QUALITY_CALIBRATION.md):
# good images: chroma_hf <= ~0.11, edgy_share <= ~0.31; pure-noise outputs: chroma_hf >= 0.18, edgy_share >= 0.39.
FAIL = {"chroma_hf": 0.16, "edgy_share": 0.36}
WARN = {"chroma_hf": 0.115, "edgy_share": 0.32}
MIN_STD = 0.03          # a flat, blank frame

STATES = ("generated", "technically_validated", "reference_checked", "awaiting_review", "approved", "rejected",
          "technical_failed")


def technical_check(data: bytes, expected: tuple[int | None, int | None] | None = None) -> dict:
    """Technical integrity of one image file. status: passed | warning | failed."""
    try:
        m = measure(data)
    except Exception as exc:  # noqa: BLE001 - any decode problem is a failed check
        return {"status": "failed", "version": VERSION, "reasons": [f"The file cannot be read as an image ({exc.__class__.__name__})."],
                "metrics": {}}
    failed, warn, notes = [], [], []
    if expected and all(expected) and (m["width"], m["height"]) != tuple(expected):
        # framing is fitted later (crop/scale); recorded so a wrong workflow is visible, not a defect of the picture
        notes.append(f"The image is {m['width']}x{m['height']}, not the {expected[0]}x{expected[1]} that was asked for.")
    if m["std"] < MIN_STD:
        failed.append("The image is almost a flat colour (blank or black frame).")
    if m["chroma_hf"] >= FAIL["chroma_hf"] or m["edgy_share"] >= FAIL["edgy_share"]:
        failed.append("The image is broken up into fine colour noise - a corrupted generation, not a picture.")
    elif m["chroma_hf"] >= WARN["chroma_hf"] or m["edgy_share"] >= WARN["edgy_share"]:
        warn.append("Unusually high fine-detail colour noise. Corrupted and good images overlap here: look closely "
                    "at faces, hands and edges before approving.")
    status = "failed" if failed else "warning" if warn else "passed"
    return {"status": status, "version": VERSION, "reasons": failed + warn, "notes": notes, "metrics": m,
            "thresholds": {"fail": FAIL, "warn": WARN, "min_std": MIN_STD}}


def validate_asset(db: Session, asset: Asset, commit: bool = True) -> dict:
    """Run (or re-run) the technical check of an asset's file and store it on the asset."""
    path = DATA_DIR / asset.relative_path
    if not path.exists():
        result = {"status": "failed", "version": VERSION, "reasons": ["The image file is missing."], "metrics": {}}
    else:
        w, h = (asset.spec or {}).get("width"), (asset.spec or {}).get("height")
        hires = (((asset.generation or {}).get("settings") or {}).get("hires") or {})
        if w and h and hires:   # High Quality profile: the refining pass renders at a larger size
            w, h = round(w * float(hires.get("scale", 1.5)) / 8) * 8, round(h * float(hires.get("scale", 1.5)) / 8) * 8
        expected = (w, h)
        result = technical_check(path.read_bytes(), expected if asset.kind == "image" and asset.shot_id else None)
    result["checked_at"] = utc_now().isoformat()
    generation = dict(asset.generation or {})
    generation["validation"] = result
    asset.generation = generation
    flag_modified(asset, "generation")
    if commit:
        db.commit()
    return result


def technical(asset: Asset) -> dict | None:
    return (asset.generation or {}).get("validation")


REFERENCE_PROBLEMS = ("drift", "contested")


def reference_summary(consistency: list[dict] | None) -> dict:
    """Advisory reference-consistency status from drift.report() results for one image."""
    items = consistency or []
    if not items:
        return {"status": "not_checked", "advisory": True, "problems": []}
    problems = []
    pending = False
    for c in items:
        if c.get("verdict") in REFERENCE_PROBLEMS:
            problems.append(f"{c['identity']}: {'reviewers disagree' if c['verdict'] == 'contested' else 'looks different from its reference'}")
        elif c.get("job_status") == "failed":
            problems.append(f"{c['identity']}: the check did not finish ({c.get('error') or 'failed'}) - not verified")
        elif c.get("job_status") in ("queued", "running"):
            pending = True
    status = "problems" if problems else "pending" if pending else "consistent"
    return {"status": status, "advisory": True, "problems": problems}


def review_state(asset: Asset, consistency: list[dict] | None = None) -> dict:
    """Where an image is in the review flow, and whether it may be approved."""
    tech = technical(asset)
    ref = reference_summary(consistency)
    legacy = asset.status == "approved" and not (asset.generation or {}).get("approval")
    if asset.status == "rejected":
        state = "rejected"
    elif asset.status == "approved":
        state = "approved"
    elif tech is None:
        state = "generated"
    elif tech["status"] == "failed":
        state = "technical_failed"
    elif ref["status"] in ("not_checked", "pending"):
        state = "technically_validated"
    else:
        state = "awaiting_review"
    blockers = []
    if tech is not None and tech["status"] == "failed":
        blockers.append("Technical check failed: " + " ".join(tech["reasons"]))
    needs_ack = []
    if tech is not None and tech["status"] == "warning":
        needs_ack.extend(tech["reasons"])
    needs_ack.extend(ref["problems"])
    return {"state": state, "technical": tech, "reference": ref, "can_approve": not blockers and asset.status != "approved",
            "approval_blockers": blockers, "needs_acknowledgement": needs_ack, "approved_before_validation": legacy,
            "approval": (asset.generation or {}).get("approval")}


def approval_problem(db: Session, asset: Asset, consistency: list[dict] | None, acknowledged: bool) -> tuple[str, int] | None:
    """Why this image cannot be approved now (message, http status), or None. Runs the technical check if missing."""
    if technical(asset) is None or technical(asset).get("version") != VERSION:
        validate_asset(db, asset, commit=False)
    state = review_state(asset, consistency)
    if state["approval_blockers"]:
        return " ".join(state["approval_blockers"]) + " Regenerate this shot instead.", 409
    if state["needs_acknowledgement"] and not acknowledged:
        return ("Look at this image before approving: " + " ".join(state["needs_acknowledgement"])
                + " Confirm that you looked at it to approve it anyway."), 428
    return None


def record_approval(asset: Asset, acknowledged: list[str], reviewer: str) -> None:
    """Approval is bound to this exact file."""
    generation = dict(asset.generation or {})
    generation["approval"] = {"sha256": asset.sha256, "at": utc_now().isoformat(), "by": reviewer,
                              "acknowledged": acknowledged, "validation_version": VERSION}
    asset.generation = generation
    flag_modified(asset, "generation")
