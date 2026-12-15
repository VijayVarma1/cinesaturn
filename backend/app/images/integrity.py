"""
Technical image-integrity measurements (Pillow only, no extra dependencies).

They describe *how* an image is built, not whether it is beautiful: brightness and contrast, high-frequency energy
(fine-grained noise and the fragmented blue/orange patterns of a diverged generation raise it sharply), the share of
"edgy" pixels, high-frequency energy in the colour channels (chroma noise), and how much of the image survives a
coarse downscale (a coherent picture keeps its structure; noise does not).

Thresholds are calibrated on real Cinesaturn output (see docs/release/IMAGE_QUALITY_CALIBRATION.md) and are used by
app.images.validation to *block* clearly corrupted images. They never approve anything: passing them only means the
file is technically sound.
"""
from __future__ import annotations

import io

from PIL import Image, ImageChops, ImageFilter, ImageStat

_LAPLACE = ImageFilter.Kernel((3, 3), [0, -1, 0, -1, 4, -1, 0, -1, 0], scale=1, offset=0)
_LAPLACE_NEG = ImageFilter.Kernel((3, 3), [0, 1, 0, 1, -4, 1, 0, 1, 0], scale=1, offset=0)
EDGY_LEVEL = 38            # |laplacian| above ~0.15 of full scale counts as a strong local change


def _abs_laplacian(channel: Image.Image) -> Image.Image:
    return ImageChops.add(channel.filter(_LAPLACE), channel.filter(_LAPLACE_NEG))


def _mean(img: Image.Image) -> float:
    return ImageStat.Stat(img).mean[0] / 255.0


def measure(data: bytes) -> dict:
    """Measurements of one image (bytes of PNG/JPEG). Raises on unreadable data."""
    im = Image.open(io.BytesIO(data))
    im.load()
    rgb = im.convert("RGB")
    w, h = rgb.size
    # work on a fixed size so the numbers are comparable between resolutions
    work = rgb.resize((768, round(768 * h / w)), Image.BICUBIC) if w > 768 else rgb
    gray = work.convert("L")
    lap = _abs_laplacian(gray)
    hist = lap.histogram()
    edgy = sum(hist[EDGY_LEVEL:]) / max(1, sum(hist))
    _, cb, cr = work.convert("YCbCr").split()
    chroma_hf = _mean(_abs_laplacian(cb)) + _mean(_abs_laplacian(cr))
    small = work.resize((max(1, work.width // 8), max(1, work.height // 8)), Image.BICUBIC).resize(work.size, Image.BICUBIC)
    coarse = _mean(ImageChops.difference(work, small).convert("L"))
    stat = ImageStat.Stat(gray)
    return {"width": w, "height": h, "mean": round(stat.mean[0] / 255, 3), "std": round(stat.stddev[0] / 255, 3),
            "hf": round(_mean(lap), 4), "edgy_share": round(edgy, 3), "chroma_hf": round(chroma_hf, 4),
            "coarse_residual": round(coarse, 4)}
