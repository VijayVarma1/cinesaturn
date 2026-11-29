"""
Consistency (drift) check — Phase 7.1, B-26.

Compares shot images with the approved reference image of every identity they show, using the local vision
model (task `image_understanding`, qwen2.5vl). Advisory only: results are shown next to the images and never
approve, reject or regenerate anything. Runs as ordinary AI jobs, so the GPU coordinator hands the GPU from
ComfyUI to Ollama first.

Phase 11.8: a second, independent reviewer. When a local image encoder is installed (app.ai.embeddings), the
reference and the frame are also compared as embeddings - a number the vision model cannot talk itself into.
When the two reviewers disagree the result is "contested" and a person decides. Without an encoder the vision
model's verdict stands alone, as before.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.embeddings import image_similarity
from app.ai.jobs import create_text_job, run_job
from app.core.config import DATA_DIR
from app.models import GenerationJob, Project
from app.models.gpu_asset import Asset
from app.models.storyboard import VisualIdentity

TASK = "image_understanding"
KIND = "consistency_check"
# Live finding (Phase 7.1): asked for a 0-100 score, qwen2.5vl gave 80-100 while describing a different
# product ("black ... different design"). The model therefore only lists differences (first, so it looks
# before it judges) and answers concrete yes/no questions; verdict and score are derived here.
CHECKS = ("colours_match", "shape_matches", "details_match", "same_subject")
FEATURES = {
    "prop": ("colours and finishes", "overall shape and proportions", "parts, controls and distinctive details"),
    "character": ("hair colour and skin tone", "face shape and build", "clothing, glasses and accessories"),
    "location": ("colours and materials", "layout and architecture", "fixed furnishings and distinctive details"),
}
SCHEMA = {
    "type": "object",
    "properties": {
        "present": {"type": "boolean"},
        "differences": {"type": "array", "items": {"type": "string"}, "maxItems": 6},
        "colours_match": {"type": "boolean"},
        "shape_matches": {"type": "boolean"},
        "details_match": {"type": "boolean"},
        "same_subject": {"type": "boolean"},
    },
    "required": ["present", "differences", *CHECKS],
}
SYSTEM = ("You check visual continuity for a film. You compare one subject between a reference image and a frame. "
          "Judge only that subject's identity. Ignore lighting, pose, camera angle, crop and background unless they "
          "change what the subject is. Answer in JSON.")


# Embedding thresholds (cosine of unit vectors, whole images). A reference portrait and a wide shot of the same
# person differ a lot, so only a very low score counts as "a different subject"; calibrate on your own frames (B-33).
SIM_DIFFERENT = {"character": 0.30, "prop": 0.30, "location": 0.35}
SIM_SAME = 0.60


class DriftError(Exception):
    def __init__(self, message: str, status_code: int = 409):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _prompt(kind: str, name: str) -> str:
    colours, shape, details = FEATURES.get(kind, FEATURES["prop"])
    return (f"Image 1 is the approved reference for the {kind} \"{name}\". Image 2 is a frame from the film.\n"
            f"present: is the {kind} \"{name}\" visible in image 2?\n"
            f"differences: list every visible difference of this {kind} between the two images (empty list if none).\n"
            f"colours_match: are its {colours} the same?\n"
            f"shape_matches: is its {shape} the same?\n"
            f"details_match: are its {details} the same?\n"
            f"same_subject: could image 2 show exactly the same {kind} as image 1?\n"
            "Answer false whenever a listed difference concerns that question.")


def verdict(data: dict) -> dict:
    """Deterministic verdict from the model's yes/no answers."""
    if not data.get("present"):
        return {"present": False, "consistency": None, "verdict": "absent", "failed_checks": []}
    failed = [c for c in CHECKS if data.get(c) is not True]
    score = round(100 * (len(CHECKS) - len(failed)) / len(CHECKS))
    return {"present": True, "consistency": score, "failed_checks": failed,
            "verdict": "consistent" if not failed else "drift"}


def panel(result: dict, similarity: float | None, kind: str) -> dict:
    """Combine the vision verdict with the embedding score. Disagreement -> 'contested' (a person decides)."""
    result = {**result, "embedding_similarity": similarity, "reviewers": ["vision"], "contested": False}
    if similarity is None or not result.get("present"):
        return result
    low = SIM_DIFFERENT.get(kind, 0.30)
    seen = "drift" if similarity < low else "consistent" if similarity >= SIM_SAME else "unsure"
    result["reviewers"], result["embedding_verdict"] = ["vision", "embedding"], seen
    if (result["verdict"], seen) in (("consistent", "drift"), ("drift", "consistent")):
        result["contested"], result["vision_verdict"], result["verdict"] = True, result["verdict"], "contested"
    return result


def _shot_assets(db: Session, project: Project, asset_ids: list[int] | None) -> list[Asset]:
    from app.images.service import _assets, _specs

    sb, specs = _specs(db, project)
    assets = _assets(db, project.id, sb.id)
    if asset_ids:
        chosen = [a for a in assets if a.id in set(asset_ids)]
        if len(chosen) != len(set(asset_ids)):
            raise DriftError("Some images are not shot images of the approved storyboard.", 422)
        return chosen
    by_shot: dict[str, list[Asset]] = {}
    for a in assets:
        if a.status != "rejected" and a.shot_id in specs:
            by_shot.setdefault(a.shot_id, []).append(a)
    picked = []
    for items in by_shot.values():
        approved = [a for a in items if a.status == "approved"]
        picked.append(approved[0] if approved else max(items, key=lambda a: a.variant))
    return picked


def start(db: Session, project: Project, asset_ids: list[int] | None = None) -> list[str]:
    from app.images.references import current_reference

    pairs = []
    for asset in _shot_assets(db, project, asset_ids):
        if (asset.generation or {}).get("provider") == "text_card":
            continue
        for identity_id in dict.fromkeys(r["id"] for r in asset.spec.get("identity_refs") or []):
            identity = db.get(VisualIdentity, identity_id)
            reference = current_reference(db, identity) if identity else None
            if reference is not None:
                pairs.append((asset, identity, reference))
    if not pairs:
        raise DriftError("No shot image shows an identity that has a reference image. Set references in Storyboard Studio.")
    job_ids = []
    for asset, identity, reference in pairs:
        used = {r.get("asset_id") for r in asset.spec.get("references") or []}
        similarity = image_similarity(DATA_DIR / reference.relative_path, DATA_DIR / asset.relative_path)
        job = create_text_job(
            db, task=TASK, prompt=_prompt(identity.kind, identity.name), system=SYSTEM, json_schema=SCHEMA,
            project_id=project.id, options={"temperature": 0},
            metadata={"kind": KIND, "asset_id": asset.id, "shot_id": asset.shot_id, "identity_id": identity.id,
                      "identity": identity.name, "identity_kind": identity.kind, "reference_asset_id": reference.id,
                      "generated_with_reference": reference.id in used, "embedding_similarity": similarity},
            images=[{"relative_path": reference.relative_path, "sha256": reference.sha256},
                    {"relative_path": asset.relative_path, "sha256": asset.sha256}])
        job_ids.append(job.id)
    return job_ids


def run_all(job_ids: list[str]) -> None:
    for job_id in job_ids:
        run_job(job_id)


def report(db: Session, project_id: int) -> dict[int, list[dict]]:
    """Latest result per (image, identity) — {asset_id: [result, ...]}."""
    jobs = db.scalars(select(GenerationJob).where(GenerationJob.project_id == project_id, GenerationJob.task == TASK)
                      .order_by(GenerationJob.created_at.desc()).limit(2000))
    seen, out = set(), {}
    for job in jobs:
        meta = (job.request or {}).get("metadata") or {}
        if meta.get("kind") != KIND:
            continue
        key = (meta["asset_id"], meta["identity_id"])
        if key in seen:
            continue
        seen.add(key)
        result = {"identity": meta["identity"], "identity_kind": meta["identity_kind"],
                  "reference_asset_id": meta["reference_asset_id"],
                  "generated_with_reference": meta.get("generated_with_reference", False),
                  "job_status": job.status, "error": job.error_message}
        data = job.result_json or {}
        if job.status == "succeeded" and data:
            diffs = data.get("differences") or []
            diffs = [diffs] if isinstance(diffs, str) else [str(d) for d in diffs]
            result.update(verdict(data), differences="; ".join(d for d in diffs if d)[:300])
            result = panel(result, meta.get("embedding_similarity"), meta["identity_kind"])
        out.setdefault(meta["asset_id"], []).append(result)
    return out
