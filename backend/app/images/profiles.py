"""
Image quality profiles for the RTX 3060 12 GB (image-quality transformation, Dec 2026).

Each profile is a small set of overrides on top of the image task's settings in ai_providers.json. Only profiles that
were run on the real GPU in the calibration suite (tools/image_calibration.py suite; results in
docs/release/IMAGE_QUALITY_CALIBRATION.md) are offered: `tested` records that evidence, and an untested profile is
never listed. All three use the installed Juggernaut XL checkpoint, the same reference (IPAdapter) settings and the
same 1344x768 composition, so switching profile never changes what a shot shows - only how finely it is rendered.

"Standard" here is an image profile (fewer sampling steps). It is not the Standard operating mode, in which images are
not generated at all.
"""
from __future__ import annotations

PROFILES: dict[str, dict] = {
    "standard": {
        "label": "Standard (faster)",
        "description": "About 3/4 of the model's sampling steps (22 instead of 30 for Juggernaut XL) at 1344x768: a "
                       "few seconds less per image, slightly softer fine detail.",
        "overrides": {"steps_factor": 0.75},
        "tested": True,
    },
    "gpu_production": {
        "label": "GPU Production (default)",
        "description": "The model's own calibrated sampling settings at 1344x768 - the default for every workflow.",
        "overrides": {},
        "tested": True,
    },
    "high_quality": {
        "label": "High Quality (slower)",
        "description": "GPU Production plus a second refining pass on a 1.5x upscaled latent: 2016x1152 output with "
                       "finer faces, hands and textures. About 1.6x the time per image (measured 37-40 s instead of 23-26 s).",
        "overrides": {"hires": {"scale": 1.5, "denoise": 0.45, "steps": 20, "method": "bislerp"}},
        "tested": True,
    },
}
DEFAULT = "gpu_production"


def available() -> list[dict]:
    return [{"key": k, "label": p["label"], "description": p["description"], "default": k == DEFAULT}
            for k, p in PROFILES.items() if p["tested"]]


def apply(settings: dict, profile: str | None) -> tuple[dict, str]:
    """Settings for a profile (unknown or untested -> ValueError). Returns (settings, profile key)."""
    key = profile or DEFAULT
    p = PROFILES.get(key)
    if p is None or not p["tested"]:
        raise ValueError(f"Unknown or untested image quality profile: {key}")
    overrides = dict(p["overrides"])
    factor = overrides.pop("steps_factor", None)
    out = {**settings, **overrides, "quality_profile": key}
    if factor and settings.get("steps"):
        out["steps"] = int(int(settings["steps"]) * factor)   # per model: 30 -> 22
    return out, key
