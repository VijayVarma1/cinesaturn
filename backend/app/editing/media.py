"""Which media each timeline clip renders from (Phase 11): its approved animated clip, or its approved still.

Both previews and the final film use this, so the same integrity rules hold everywhere: only APPROVED assets,
only the exact bytes the timeline recorded (SHA-256), never a candidate or a changed file.
"""

import hashlib
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.config import DATA_DIR
from app.editing.timeline import TimelineError
from app.models.gpu_asset import Asset


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _checked(db: Session, asset_id: int | None, expected_sha: str | None, what: str, sid: str) -> tuple[Asset, Path]:
    asset = db.get(Asset, asset_id) if asset_id else None
    path = DATA_DIR / asset.relative_path if asset else None
    if asset is None or asset.status != "approved" or not path.exists() or _sha256(path) != asset.sha256 \
            or (expected_sha and expected_sha != asset.sha256):
        raise TimelineError(f"{sid}: {what} is missing, not approved, or its file changed (SHA-256 mismatch). "
                            "Rendering stopped.")
    return asset, path


def resolve(db: Session, clips: list[dict], line_starts: dict[int, float] | None = None,
            clip_starts: list[float] | None = None) -> tuple[list[tuple[str, int, int]], list[dict]]:
    """Return (sources, clips) for the renderer. A clip that plays an animated clip is returned as a copy marked
    source="video" with its length and mode; a lip-sync clip gets video_offset so its line starts in sync with the
    approved mix (line_starts: speech asset id -> start in the film; clip_starts: start of each clip)."""
    sources, out = [], []
    for i, c in enumerate(clips):
        sid = c["shot_id"]
        if c.get("video_asset_id") and c.get("use_video", True):
            video, path = _checked(db, c["video_asset_id"], c.get("video_sha256"), "animated clip", sid)
            spec = video.spec or {}
            marked = {**c, "source": "video", "video_seconds": spec.get("seconds"), "video_mode": spec.get("mode")}
            speech = (spec.get("speech") or {}).get("asset_id")
            if spec.get("mode") == "lipsync" and line_starts and clip_starts and speech in line_starts:
                marked["video_offset"] = round(max(0.0, line_starts[speech] - clip_starts[i]), 3)
            sources.append((str(path), video.width or 832, video.height or 480))
            out.append(marked)
        else:
            image, path = _checked(db, c.get("asset_id"), c.get("asset_sha256"), "image", sid)
            sources.append((str(path), image.width or 1536, image.height or 640))
            out.append(c)
    return sources, out
