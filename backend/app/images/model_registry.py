"""
Image-model registry (multi-model image generation, Dec 2026).

Cinesaturn discovers image-generation checkpoints in the ComfyUI model folders it is configured with (ComfyUI's own
models/checkpoints and every `checkpoints` entry of ComfyUI's extra_model_paths.yaml). Nothing is hard-coded: a new
compatible file placed there is found on the next scan (at startup, when Image Studio or Settings opens or refreshes
the model list, or on an explicit rescan), inspected, and offered for selection only after a real generation test on
the GPU has passed ("Validate").

Inspection reads only the safetensors header (a few hundred kB), never the weights:
* architecture from the tensor names (SDXL / SDXL refiner / SD 1.x / SD3 / FLUX / unknown);
* whether the VAE and text encoders are inside the file;
* the file's own metadata (modelspec title, version, licence) where it has any.
Anything that cannot be established is reported as "Unknown", never guessed.

Model-specific settings come from config/image_models.json (the shipped catalogue of calibrated models, copied to the
user's settings folder and editable there). A model that the catalogue does not know gets the generic settings of its
family, clearly labelled as not calibrated for that model. Juggernaut XL keeps its existing settings from
ai_providers.json unchanged.

Cached facts (file size + modification time -> header inspection, SHA-256, validation result) live in
image_model_state.json beside the other settings, so large files are not re-read unless they change.
"""
from __future__ import annotations

import hashlib
import json
import os
import struct
import threading
import time
from copy import deepcopy
from pathlib import Path

from app.core import config as cfg
from app.core.logging import get_logger

_log = get_logger("images.models")

CATALOG_FILE = "image_models.json"
STATE_FILE = "image_model_state.json"
EXTENSIONS = (".safetensors",)
SKIP_SUFFIXES = (".partial", ".tmp", ".download")

READY = "ready"
AVAILABLE = "available"                    # found and compatible, not validated yet
VALIDATING = "validating"
MISSING_DEPENDENCIES = "missing_dependencies"
UNSUPPORTED = "unsupported_architecture"
INCOMPATIBLE = "incompatible_configuration"
FAILED = "failed_to_load"
UNAVAILABLE = "temporarily_unavailable"
MISSING = "missing"                        # known before, file no longer found
STATUS_LABELS = {
    READY: "Ready", AVAILABLE: "Available - not validated yet", VALIDATING: "Validating",
    MISSING_DEPENDENCIES: "Missing dependencies", UNSUPPORTED: "Unsupported architecture",
    INCOMPATIBLE: "Incompatible configuration", FAILED: "Failed to load", UNAVAILABLE: "Temporarily unavailable",
    MISSING: "File not found (moved or removed)",
}
SUPPORTED_ARCHITECTURES = {"sdxl"}
ARCH_LABELS = {"sdxl": "SDXL", "sdxl_refiner": "SDXL refiner", "sd1": "Stable Diffusion 1.x", "sd2": "Stable Diffusion 2.x",
               "sd3": "Stable Diffusion 3", "flux": "FLUX", "unknown": "Unknown"}

_LOCK = threading.RLock()
_VALIDATING: dict[str, dict] = {}
_LAST_SCAN: dict = {"at": 0.0, "models": None}


# ------------------------------------------------------------------ folders

def _comfy_dir() -> Path | None:
    from app.ai.comfyui_runtime import comfyui_dir
    override = os.environ.get("CINEFORGE_IMAGE_MODEL_ROOT")     # tests and portable setups
    if override:
        return Path(override)
    try:
        return comfyui_dir()
    except Exception:  # noqa: BLE001
        return None


def _extra_paths(comfy: Path) -> dict[str, list[Path]]:
    """Folders per model kind from ComfyUI's extra_model_paths.yaml (simple reader, no YAML dependency)."""
    f = comfy / "extra_model_paths.yaml"
    out: dict[str, list[Path]] = {}
    if not f.is_file():
        return out
    base = None
    pending = None
    for raw in f.read_text(encoding="utf-8-sig", errors="replace").splitlines():
        line = raw.split("#", 1)[0].rstrip()
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip())
        text = line.strip()
        if indent == 0:                      # a new section
            base, pending = None, None
            continue
        if pending and indent > pending[1] and ":" not in text:
            out.setdefault(pending[0], []).append(Path(base or "") / text)
            continue
        pending = None
        if ":" not in text:
            continue
        key, value = (s.strip().strip('"').strip("'") for s in text.split(":", 1))
        if key == "base_path":
            base = value
        elif key == "is_default":
            continue
        elif value == "|":
            pending = (key, indent)
        elif value:
            out.setdefault(key, []).append(Path(base or "") / value)
    return out


def folders(kind: str) -> list[Path]:
    """Existing folders ComfyUI reads `kind` models from (checkpoints, vae, clip_vision, ipadapter, upscale_models...)."""
    comfy = _comfy_dir()
    if comfy is None:
        return []
    candidates = [comfy / "models" / kind] + _extra_paths(comfy).get(kind, [])
    seen, out = set(), []
    for p in candidates:
        key = os.path.normcase(str(p.resolve())) if p.exists() else None
        if key and key not in seen and p.is_dir():
            seen.add(key)
            out.append(p)
    return out


def _files(kind: str) -> list[tuple[str, Path]]:
    """(ComfyUI name, path) of model files of a kind, including one level of subfolders."""
    out = []
    for root in folders(kind):
        for p in sorted(root.rglob("*")):
            if not p.is_file() or p.suffix.lower() not in EXTENSIONS or p.name.endswith(SKIP_SUFFIXES):
                continue
            rel = p.relative_to(root)
            if len(rel.parts) > 2:
                continue
            out.append((os.sep.join(rel.parts), p))
    return out


# ------------------------------------------------------------------ settings files

def _read_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return default


def catalog() -> dict:
    user = cfg.CONFIG_DIR / CATALOG_FILE
    data = _read_json(user, None)
    if data is None:
        data = _read_json(cfg.BACKEND_DIR / "config" / CATALOG_FILE, {})
    return {"models": data.get("models", {}), "families": data.get("families", {})}


def _state() -> dict:
    return _read_json(cfg.CONFIG_DIR / STATE_FILE, {})


def _save_state(state: dict) -> None:
    path = cfg.CONFIG_DIR / STATE_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(state, indent=1), encoding="utf-8")
    tmp.replace(path)


def _fingerprint(p: Path) -> dict:
    st = p.stat()
    return {"bytes": st.st_size, "mtime": int(st.st_mtime)}


# ------------------------------------------------------------------ inspection

def inspect_header(path: Path) -> dict:
    """Architecture and contents from the safetensors header only."""
    with open(path, "rb") as fh:
        raw = fh.read(8)
        if len(raw) != 8:
            raise ValueError("file too short")
        (n,) = struct.unpack("<Q", raw)
        if n <= 0 or n > 100_000_000:
            raise ValueError("not a safetensors file")
        header = json.loads(fh.read(n))
    meta = header.pop("__metadata__", {}) or {}
    keys = list(header.keys())

    def has(prefix):
        return any(k.startswith(prefix) for k in keys)

    if has("double_blocks.") or has("model.diffusion_model.double_blocks."):
        arch = "flux"
    elif has("model.diffusion_model.joint_blocks."):
        arch = "sd3"
    elif has("conditioner.embedders.1.model.") and has("model.diffusion_model.label_emb."):
        arch = "sdxl"
    elif has("conditioner.embedders.0.model.") and has("model.diffusion_model.label_emb."):
        arch = "sdxl_refiner"
    elif has("model.diffusion_model.label_emb."):      # SDXL UNet without its text encoders
        arch = "sdxl"
    elif has("cond_stage_model.model."):
        arch = "sd2"
    elif has("cond_stage_model.transformer.") or has("model.diffusion_model.input_blocks."):
        arch = "sd1"
    else:
        arch = "unknown"
    dtypes = sorted({v.get("dtype") for v in header.values() if isinstance(v, dict) and v.get("dtype")})
    return {
        "architecture": arch,
        "has_vae": has("first_stage_model."),
        "has_text_encoders": has("conditioner.embedders.") or has("cond_stage_model."),
        "has_unet": has("model.diffusion_model."),
        "tensors": len(keys),
        "dtypes": dtypes,
        "metadata": {k: str(v)[:200] for k, v in meta.items()
                     if k.startswith("modelspec.") or k in ("ss_base_model_version", "license", "title", "version")},
    }


def sha256_file(path: Path, chunk: int = 8 * 1024 * 1024) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while True:
            b = fh.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


# ------------------------------------------------------------------ settings per model

def _ai_model(model_id: str):
    from app.ai.registry import get_config
    return next((m for m in get_config().models if m.id == model_id), None)


def configured_default_file() -> str | None:
    """Checkpoint of the image task in ai_providers.json (the studio's original image model)."""
    try:
        from app.ai.registry import resolve_task
        _, models = resolve_task("storyboard_image")
        return models[0].model_name
    except Exception:  # noqa: BLE001
        return None


def _reference_block() -> dict:
    """The SDXL IPAdapter configuration of the configured image model (shared by every SDXL checkpoint)."""
    try:
        from app.ai.registry import resolve_task
        task, models = resolve_task("storyboard_image")
        return deepcopy({**models[0].default_options, **task.options}.get("reference") or {})
    except Exception:  # noqa: BLE001
        return {}


def model_settings(key: str, entry: dict | None = None, architecture: str = "sdxl") -> tuple[dict, str]:
    """(generation settings, where they come from) for a model."""
    entry = entry if entry is not None else catalog()["models"].get(Path(key).name, {})
    source = entry.get("settings_from")
    if source:
        model = _ai_model(source)
        if model is not None:
            from app.ai.registry import resolve_task
            try:
                task, _ = resolve_task("storyboard_image")
                task_options = dict(task.options or {})
            except Exception:  # noqa: BLE001
                task_options = {}
            return {**deepcopy(model.default_options), **task_options}, f"calibrated (ai_providers.json: {source})"
    if entry.get("settings"):
        settings = deepcopy(entry["settings"])
        settings.setdefault("reference", _reference_block())
        return settings, f"calibrated ({entry.get('calibrated', 'image_models.json')})"
    family = catalog()["families"].get(architecture, {})
    settings = deepcopy(family.get("settings") or {})
    settings.setdefault("reference", _reference_block())
    return settings, f"generic {ARCH_LABELS.get(architecture, architecture)} settings - not calibrated for this model"


def _dependencies(settings: dict, info: dict) -> list[dict]:
    deps = []
    names = {kind: {n for n, _ in _files(kind)} for kind in ("vae", "clip_vision", "ipadapter")}
    if not info.get("has_vae"):
        vae = settings.get("vae")
        deps.append({"kind": "vae", "name": vae or "(none configured)", "found": bool(vae and vae in names["vae"])})
    else:
        deps.append({"kind": "vae", "name": "built into the checkpoint", "found": True})
    ref = settings.get("reference") or {}
    for kind, name in (("ipadapter", ref.get("ipadapter_model")), ("ipadapter", (ref.get("face") or {}).get("ipadapter_model")),
                       ("clip_vision", ref.get("clip_vision_model"))):
        if name:
            deps.append({"kind": kind, "name": name, "found": name in names[kind]})
    return deps


# ------------------------------------------------------------------ discovery

def scan(force: bool = False) -> list[dict]:
    """Discover models (cheap: file listing + cached header inspection). Returns model records."""
    with _LOCK:
        state = _state()
        known = state.setdefault("files", {})
        validations = state.setdefault("validations", {})
        cat = catalog()["models"]
        records = []
        seen = set()
        for name, path in _files("checkpoints"):
            seen.add(name)
            fp = _fingerprint(path)
            cached = known.get(name)
            if force or not cached or cached.get("fingerprint") != fp:
                try:
                    info = inspect_header(path)
                    err = None
                except Exception as exc:  # noqa: BLE001
                    info, err = {"architecture": "unknown"}, f"{type(exc).__name__}: {exc}"
                old_sha = (cached or {}).get("sha256") if (cached or {}).get("fingerprint") == fp else None
                cached = {"fingerprint": fp, "info": info, "error": err, "path": str(path), "sha256": old_sha}
                known[name] = cached
            records.append(_record(name, path, cached, validations.get(name), cat.get(Path(name).name, {})))
        for name, cached in list(known.items()):          # files that disappeared
            if name not in seen:
                records.append({**_record(name, Path(cached.get("path", name)), cached, validations.get(name),
                                          cat.get(Path(name).name, {})), "status": MISSING,
                                "status_label": STATUS_LABELS[MISSING], "selectable": False,
                                "detail": "The file is no longer in the model folders. Images made with it keep their record."})
        _save_state(state)
        _LAST_SCAN.update(at=time.time(), models=records)
        default = default_model(records)
        for r in records:
            r["default"] = r["key"] == default
        return records


def _record(name: str, path: Path, cached: dict, validation: dict | None, entry: dict) -> dict:
    info = cached.get("info") or {}
    arch = info.get("architecture", "unknown")
    meta = info.get("metadata") or {}
    settings, source = model_settings(name, entry, arch)
    deps = _dependencies(settings, info) if arch in SUPPORTED_ARCHITECTURES else []
    fp = cached.get("fingerprint") or {}
    valid = validation if validation and validation.get("fingerprint") == fp else None
    if cached.get("error"):
        status, detail = FAILED, f"The file could not be read: {cached['error']}"
    elif arch not in SUPPORTED_ARCHITECTURES:
        status = UNSUPPORTED
        detail = (f"{ARCH_LABELS.get(arch, arch)} checkpoints are not supported: Cinesaturn's image workflow (SDXL with "
                  "IPAdapter Plus character, location and prop references) cannot drive this architecture.")
    elif not info.get("has_unet") or not info.get("has_text_encoders"):
        status, detail = INCOMPATIBLE, "This file is not a complete checkpoint (UNet, text encoders and VAE expected)."
    elif any(not d["found"] for d in deps):
        status = MISSING_DEPENDENCIES
        detail = "Missing: " + ", ".join(f"{d['kind']} {d['name']}" for d in deps if not d["found"])
    elif name in _VALIDATING:
        status, detail = VALIDATING, "A test generation is running on the GPU."
    elif valid and valid.get("ok"):
        status, detail = READY, f"Validated {valid.get('at', '')} by a real test generation."
    elif valid:
        status, detail = FAILED, valid.get("error") or "The test generation failed."
    else:
        status, detail = AVAILABLE, "Compatible. Run Validate to test it on the GPU before using it."
    gb = (fp.get("bytes") or 0) / 1024 ** 3
    vram = entry.get("peak_vram_gb")
    return {
        "key": name, "file_name": Path(name).name, "path": str(path),
        "display_name": entry.get("display_name") or meta.get("modelspec.title") or Path(name).stem,
        "family": entry.get("family") or ARCH_LABELS.get(arch, "Unknown"),
        "architecture": arch,
        "version": entry.get("version") or meta.get("modelspec.version") or "Unknown",
        "file_bytes": fp.get("bytes"), "sha256": cached.get("sha256"),
        "expected_sha256": entry.get("sha256"),
        "checksum_matches": (cached.get("sha256") == entry["sha256"]) if cached.get("sha256") and entry.get("sha256") else None,
        "licence": entry.get("licence") or meta.get("modelspec.license") or "Unknown",
        "source": entry.get("source") or "Unknown",
        "status": status, "status_label": STATUS_LABELS[status], "detail": detail,
        "selectable": status == READY,
        "dependencies": deps,
        "contains": {"vae": info.get("has_vae"), "text_encoders": info.get("has_text_encoders"), "dtypes": info.get("dtypes")},
        "reference_conditioning": "SDXL IPAdapter Plus (character face, location, prop)" if arch == "sdxl" else "Not supported",
        "settings": {k: settings.get(k) for k in ("steps", "cfg", "sampler", "scheduler", "vae")},
        "settings_source": source,
        "recommended_resolution": entry.get("resolution") or ("1344x768 (16:9)" if arch == "sdxl" else "Unknown"),
        "vram": (f"{vram} GB peak measured on the RTX 3060" if vram else
                 f"~{gb + 3.6:.1f} GB estimated (checkpoint + references)" if gb else "Unknown"),
        "notes": entry.get("notes", ""),
        "validation": valid,
    }


def models(refresh: bool = False, max_age: float = 30.0) -> list[dict]:
    with _LOCK:
        if refresh or _LAST_SCAN["models"] is None or time.time() - _LAST_SCAN["at"] > max_age:
            return scan()
        return deepcopy(_LAST_SCAN["models"])


def get(key: str, refresh: bool = False) -> dict | None:
    return next((m for m in models(refresh) if m["key"] == key), None)


def default_model(records: list[dict] | None = None) -> str | None:
    chosen = _state().get("default_model")
    return chosen or configured_default_file()


def set_default(key: str) -> dict:
    m = get(key, refresh=True)
    if m is None:
        raise RegistryError("That model was not found in the model folders.", 404)
    if not m["selectable"]:
        raise RegistryError(f"{m['display_name']} is not ready ({m['status_label']}). Validate it first.")
    with _LOCK:
        state = _state()
        state["default_model"] = key
        _save_state(state)
    return {**m, "default": True}


class RegistryError(Exception):
    def __init__(self, message: str, status_code: int = 409):
        super().__init__(message)
        self.message, self.status_code = message, status_code


def generation_config(key: str) -> tuple[dict, dict]:
    """(model record, settings) for generating with a model; refuses models that are not ready.
    The studio's configured image model keeps working before it has been validated (existing projects)."""
    m = get(key)
    if m is None:
        m = get(key, refresh=True)
    if m is None:
        if key == configured_default_file():
            settings, source = model_settings(key)
            return {"key": key, "file_name": key, "display_name": key, "status": "configured", "settings_source": source,
                    "selectable": True}, settings
        raise RegistryError(f"The image model {key} was not found in the model folders.", 404)
    if not m["selectable"] and not (key == configured_default_file() and m["status"] == AVAILABLE):
        raise RegistryError(f"{m['display_name']} cannot be used: {m['status_label']}. {m['detail']}")
    settings, _ = model_settings(key, None, m["architecture"])
    return m, settings


# ------------------------------------------------------------------ validation (a real test generation)

VALIDATION_PROMPT = ("cinematic film still of a female engineer in a high-visibility vest in an industrial control room, "
                     "photorealistic, detailed, natural light")


def _reference_png() -> bytes:
    """A neutral synthetic reference image (soft gradient portrait card) to prove the IPAdapter graph runs."""
    import io
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (448, 576), (200, 170, 150))
    d = ImageDraw.Draw(im)
    for y in range(576):
        d.line([(0, y), (448, y)], fill=(180 - y // 8, 150 - y // 10, 140 - y // 12))
    d.ellipse([124, 120, 324, 360], fill=(214, 180, 160))
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def validate(key: str, provider=None, sleep=time.sleep) -> dict:
    """Run a real generation (plain, then with a reference image) with this checkpoint and check the output."""
    from app.ai import gpu
    from app.ai.jobs import GPU_LOCK
    from app.ai.registry import get_provider, resolve_task
    from app.core.database import SessionLocal
    from app.images.validation import technical_check

    m = get(key, refresh=True)
    if m is None:
        raise RegistryError("That model was not found in the model folders.", 404)
    if m["status"] in (UNSUPPORTED, INCOMPATIBLE, MISSING_DEPENDENCIES, MISSING):
        raise RegistryError(f"{m['display_name']} cannot be validated: {m['detail']}")
    with _LOCK:
        if key in _VALIDATING:
            raise RegistryError("This model is already being validated.")
        _VALIDATING[key] = {"started": time.time()}
    result: dict = {"at": time.strftime("%Y-%m-%d %H:%M:%S"), "ok": False}
    try:
        path = Path(m["path"])
        fp = _fingerprint(path)
        state = _state()
        cached = state.get("files", {}).get(key, {})
        if not cached.get("sha256") or cached.get("fingerprint") != fp:
            t0 = time.perf_counter()
            cached["sha256"] = sha256_file(path)
            result["sha256_seconds"] = round(time.perf_counter() - t0, 1)
        result["sha256"] = cached["sha256"]
        if m.get("expected_sha256") and cached["sha256"] != m["expected_sha256"]:
            raise RegistryError(f"Checksum mismatch: the catalogue expects {m['expected_sha256'][:16]}..., the file is "
                                f"{cached['sha256'][:16]}...")
        settings, _ = model_settings(key, None, m["architecture"])
        if provider is None:
            _, task_models = resolve_task("storyboard_image")
            provider = get_provider(task_models[0].provider)
        with GPU_LOCK:
            with SessionLocal() as db:
                gpu.acquire(db, "image", required_bytes=int(7 * 1024 ** 3), sleep=sleep)
            base = {"prompt": VALIDATION_PROMPT, "negative_prompt": "low quality, blurry, deformed, text, watermark",
                    "width": 1024, "height": 576, "seed": 20261211}
            t0 = time.perf_counter()
            plain = provider.generate_image(base, key, {**settings, "steps": min(int(settings.get("steps", 30)), 24)},
                                            "cineforge_validation/plain", sleep=sleep)
            result["plain_seconds"] = round(time.perf_counter() - t0, 1)
            ref = {"name": "Validation reference", "kind": "character", "adapter": "face", "sha256": "0" * 64,
                   "weight": float((settings.get("reference") or {}).get("face", {}).get("weight", 0.85))}
            t0 = time.perf_counter()
            withref = provider.generate_image({**base, "seed": base["seed"] + 1, "references": [ref]}, key,
                                              {**settings, "steps": min(int(settings.get("steps", 30)), 24)},
                                              "cineforge_validation/reference", sleep=sleep,
                                              reference_images=[_reference_png()])
            result["reference_seconds"] = round(time.perf_counter() - t0, 1)
        out = cfg.DATA_DIR / "model_validation"
        out.mkdir(parents=True, exist_ok=True)
        stem = "".join(c if c.isalnum() or c in "-_." else "_" for c in Path(key).stem)
        checks = {}
        for label, r in (("plain", plain), ("reference", withref)):
            (out / f"{stem}_{label}.png").write_bytes(r["image"])
            checks[label] = technical_check(r["image"], (1024, 576))["status"]
        result["checks"] = checks
        result["images"] = [f"model_validation/{stem}_plain.png", f"model_validation/{stem}_reference.png"]
        result["ok"] = all(v != "failed" for v in checks.values())
        if not result["ok"]:
            result["error"] = "The test image failed the technical check (corrupted or blank output)."
    except RegistryError as exc:
        result["error"] = exc.message
    except Exception as exc:  # noqa: BLE001 - any failure to load or generate is a failed validation
        result["error"] = getattr(exc, "message", None) or f"{type(exc).__name__}: {exc}"
    finally:
        with _LOCK:
            _VALIDATING.pop(key, None)
            state = _state()
            files = state.setdefault("files", {})
            if key in files and result.get("sha256"):
                files[key]["sha256"] = result["sha256"]
            p = Path(m["path"])
            result["fingerprint"] = _fingerprint(p) if p.exists() else None
            state.setdefault("validations", {})[key] = result
            _save_state(state)
    _log.info("validated image model %s: ok=%s %s", key, result["ok"], result.get("error") or "")
    scan()
    return result


def validate_async(key: str) -> None:
    threading.Thread(target=lambda: _safe_validate(key), daemon=True, name=f"validate-{key}").start()


def _safe_validate(key: str) -> None:
    try:
        validate(key)
    except RegistryError:
        pass


def model_id(key: str, configured=None) -> str:
    """Short id stored with generation jobs: the catalogue id, the configured model's id, or ckpt:<file stem>."""
    entry = catalog()["models"].get(Path(key).name, {})
    if entry.get("id"):
        return entry["id"][:64]
    if configured is not None and key == getattr(configured, "model_name", None):
        return configured.id
    return ("ckpt:" + Path(key).stem)[:64]


# ------------------------------------------------------------------ watching the model folders

def _listing() -> tuple:
    items = []
    for root in folders("checkpoints"):
        try:
            for p in root.rglob("*.safetensors"):
                st = p.stat()
                items.append((str(p), st.st_size, int(st.st_mtime)))
        except OSError:
            continue
    return tuple(sorted(items))


def start_watcher(interval: float = 60.0) -> None:
    """Re-scan when a checkpoint folder changes (polling the listing: works on every filesystem, reads no weights)."""
    def run():
        last = None
        while True:
            try:
                now = _listing()
                if last is not None and now != last:
                    _log.info("image model folders changed; rescanning")
                    scan()
                last = now
            except Exception as exc:  # noqa: BLE001
                _log.warning("image model watcher: %s", exc)
            time.sleep(interval)

    threading.Thread(target=run, daemon=True, name="image-model-watcher").start()
