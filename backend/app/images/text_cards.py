"""
Text cards rendered deterministically (Phase 7).

Diffusion models cannot spell: live Product Explainer testing produced unreadable text on every
`text_card` shot. Text-card shots are therefore drawn by this renderer at the shot's native size
(9:16, 1:1, 16:9 …) with the exact words from the approved storyboard. Each card becomes a normal
*candidate* image of its shot, so a human still reviews and approves it like any other image.
"""

import hashlib
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import DATA_DIR
from app.director.service import _stage
from app.models import Project
from app.models.gpu_asset import Asset

RENDERER = "cineforge.text_card/1.0"
BACKGROUND = (28, 26, 24)
FOREGROUND = (243, 239, 232)
FONT_CANDIDATES = ["C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf",
                   "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "DejaVuSans.ttf"]
_PREFIX = re.compile(r"^\s*(text\s*card|text\s*on\s*screen|title\s*card|caption)[^:]*:\s*", re.I)


def card_text(description: str) -> str:
    """The words a text card shows: the quoted text, else the description without its 'Text card:' label."""
    body = _PREFIX.sub("", description or "", count=1).strip()
    for quote in ("'", '"', "\u2018", "\u201c"):
        closing = {"\u2018": "\u2019", "\u201c": "\u201d"}.get(quote, quote)
        start, end = body.find(quote), body.rfind(closing)
        if start != -1 and end > start:
            return body[start + 1:end].strip()
    return body.strip()


def _font(size: int):
    for path in FONT_CANDIDATES:
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def _wrap(draw: ImageDraw.ImageDraw, text: str, font, max_width: int) -> list[str]:
    lines, line = [], ""
    for word in text.split():
        trial = f"{line} {word}".strip()
        if draw.textlength(trial, font=font) <= max_width or not line:
            line = trial
        else:
            lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines


def render_card(text: str, width: int, height: int) -> bytes:
    """A centred, legible card at the native frame size. Font shrinks until the text fits the safe area."""
    import io

    image = Image.new("RGB", (width, height), BACKGROUND)
    draw = ImageDraw.Draw(image)
    safe_w, safe_h = int(width * 0.8), int(height * 0.6)
    size = max(18, min(width, height) // 11)
    while True:
        font = _font(size)
        lines = _wrap(draw, text, font, safe_w)
        line_h = int(size * 1.3)
        if (len(lines) * line_h <= safe_h and all(draw.textlength(ln, font=font) <= safe_w for ln in lines)) or size <= 18:
            break
        size = int(size * 0.9)
    top = (height - len(lines) * line_h) // 2
    for i, ln in enumerate(lines):
        w = draw.textlength(ln, font=font)
        draw.text(((width - w) / 2, top + i * line_h), ln, font=font, fill=FOREGROUND)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def create_text_cards(db: Session, project: Project, shot_ids: list[str] | None = None) -> list[Asset]:
    from app.images.service import ImageError, _specs

    stage = _stage(db, project.id, "image_generation")
    if stage is not None and stage.status in ("in_review", "approved", "completed"):
        raise ImageError("The Image generation stage is in review or approved. Reopen it to make changes.")
    sb, specs = _specs(db, project)
    cards = {sid: s for sid, s in specs.items() if s["shot"]["shot_type"] == "text_card"}
    if shot_ids:
        unknown = [sid for sid in shot_ids if sid not in cards]
        if unknown:
            raise ImageError(f"Not text-card shots of the approved storyboard: {', '.join(unknown)}", 422)
        cards = {sid: cards[sid] for sid in shot_ids}
    if not cards:
        raise ImageError("The approved storyboard has no text-card shots.", 422)
    created = []
    for sid, spec in cards.items():
        text = (spec["shot"].get("on_screen_text") or "").strip() or card_text(spec["shot"]["description"])
        if not text:
            raise ImageError(f"{sid}: the shot description has no text to show.", 422)
        highest = db.scalar(select(func.max(Asset.variant)).where(Asset.storyboard_id == sb.id, Asset.shot_id == sid))
        variant = 0 if highest is None else highest + 1
        data = render_card(text, spec["width"], spec["height"])
        relative = Path("assets") / f"project_{project.id}" / f"storyboard_{sb.id}" / f"{sid}_v{variant:02d}_card.png"
        target = DATA_DIR / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        asset = Asset(project_id=project.id, kind="image", status="candidate", storyboard_id=sb.id, shot_id=sid,
                      variant=variant, relative_path=relative.as_posix(), sha256=hashlib.sha256(data).hexdigest(),
                      width=spec["width"], height=spec["height"], spec={**spec, "card_text": text},
                      generation={"provider": "text_card", "renderer": RENDERER, "text": text})
        db.add(asset)
        created.append(asset)
    db.commit()
    return created
