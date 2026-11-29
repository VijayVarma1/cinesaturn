"""Local embeddings (Phase 11.8). Optional: every production runs without them.

* Image embeddings - an ONNX image encoder (DINOv2-small or a SigLIP image tower; both Apache-2.0) run on the CPU
  with onnxruntime, so it never competes with ComfyUI or Ollama for the GPU. Two files in the embeddings folder
  (CINEFORGE_EMBEDDING_DIR, <data>/models/embeddings or ai-engine/models/embeddings; see install-image-encoder.ps1):
      image_encoder.onnx   the exported encoder
      image_encoder.json   {"name": "...", "size": 224, "resize": 256, "mean": [..3], "std": [..3], "licence": "..."}
  Used as an independent second reviewer next to the vision model: a number, not an opinion.
* Text embeddings - task `text_embedding` in config/ai_providers.json (Ollama, run on the CPU). Used by document
  search; without it search is keyword-only.

Nothing here downloads anything. When a model is missing the functions return None and callers say so.
"""

import json
import logging
import math
import os
from pathlib import Path

from app.core.config import BACKEND_DIR, DATA_DIR

_log = logging.getLogger(__name__)


def _embedding_dir() -> Path:
    """CINEFORGE_EMBEDDING_DIR, else <data>/models/embeddings, else the repository's ai-engine/models/embeddings
    (where scripts/windows/install-image-encoder.ps1 puts it on the development workstation)."""
    if os.environ.get("CINEFORGE_EMBEDDING_DIR"):
        return Path(os.environ["CINEFORGE_EMBEDDING_DIR"])
    for folder in (DATA_DIR / "models" / "embeddings", BACKEND_DIR.parent / "ai-engine" / "models" / "embeddings"):
        if (folder / "image_encoder.onnx").exists():
            return folder
    return DATA_DIR / "models" / "embeddings"


EMBEDDING_DIR = _embedding_dir()
MODEL_FILE, META_FILE = "image_encoder.onnx", "image_encoder.json"


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na, nb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def read_meta(folder: Path) -> dict:
    """image_encoder.json, with or without a UTF-8 byte-order mark. Windows PowerShell 5.1 writes one with
    `Set-Content -Encoding UTF8`; plain json.loads(utf-8) then fails (0.19.0 Windows validation, 2026-11-29)."""
    data = json.loads((folder / META_FILE).read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError(f"{META_FILE} must hold a JSON object")
    return data


class OnnxImageEmbedder:
    """CPU image encoder. Imports onnxruntime and numpy only when a model is actually installed."""

    def __init__(self, folder: Path):
        import numpy as np
        import onnxruntime as ort

        meta = read_meta(folder)
        self.np = np
        self.name = meta.get("name") or "image_encoder"
        self.size = int(meta.get("size") or 224)
        self.resize = int(meta.get("resize") or self.size)     # short side before the centre crop (DINOv2: 256)
        self.mean = np.array(meta.get("mean") or [0.485, 0.456, 0.406], dtype=np.float32).reshape(3, 1, 1)
        self.std = np.array(meta.get("std") or [0.229, 0.224, 0.225], dtype=np.float32).reshape(3, 1, 1)
        options = ort.SessionOptions()
        options.intra_op_num_threads = max(1, (os.cpu_count() or 4) // 2)
        self.session = ort.InferenceSession(str(folder / MODEL_FILE), options, providers=["CPUExecutionProvider"])
        self.input = self.session.get_inputs()[0].name

    def _pixels(self, path: Path):
        from PIL import Image

        with Image.open(path) as img:
            img = img.convert("RGB")
            w, h = img.size
            scale = self.resize / min(w, h)
            img = img.resize((max(self.size, round(w * scale)), max(self.size, round(h * scale))), Image.BICUBIC)
            w, h = img.size
            left, top = (w - self.size) // 2, (h - self.size) // 2
            img = img.crop((left, top, left + self.size, top + self.size))
            arr = self.np.asarray(img, dtype=self.np.float32).transpose(2, 0, 1) / 255.0
        return (arr - self.mean) / self.std

    def embed(self, paths: list[Path]) -> list[list[float]]:
        batch = self.np.stack([self._pixels(p) for p in paths]).astype(self.np.float32)
        out = self.session.run(None, {self.input: batch})[0]
        if out.ndim == 3:          # (batch, tokens, dim): the class token
            out = out[:, 0, :]
        out = out / (self.np.linalg.norm(out, axis=1, keepdims=True) + 1e-8)
        return out.tolist()


_state: dict = {"embedder": None, "checked": False, "detail": ""}


def set_image_embedder(embedder) -> None:
    """Tests (and a settings reload) install an embedder directly; None re-detects on next use."""
    _state.update(embedder=embedder, checked=embedder is not None, detail="")


def image_embedder():
    if not _state["checked"]:
        _state["checked"] = True
        folder = EMBEDDING_DIR
        if not (folder / MODEL_FILE).exists() or not (folder / META_FILE).exists():
            _state["detail"] = f"No image encoder installed (expected {MODEL_FILE} and {META_FILE} in {folder})."
        else:
            try:
                _state["embedder"] = OnnxImageEmbedder(folder)
            except Exception as exc:   # onnxruntime missing or a broken model: stay usable without it
                _state["detail"] = f"The image encoder could not be loaded: {type(exc).__name__}: {exc}"[:300]
                _log.warning(_state["detail"])
    return _state["embedder"]


def status() -> dict:
    embedder = image_embedder()
    return {"image_embedding": bool(embedder), "image_model": getattr(embedder, "name", None),
            "detail": "" if embedder else _state["detail"], "folder": str(EMBEDDING_DIR)}


def embed_images(paths: list[Path]) -> list[list[float]] | None:
    """Unit vectors for the images, or None when no encoder is installed or it fails."""
    embedder = image_embedder()
    if embedder is None or not paths:
        return None
    try:
        return embedder.embed(list(paths))
    except Exception as exc:
        _log.warning("Image embedding failed: %s", exc)
        return None


def image_similarity(a: Path, b: Path) -> float | None:
    vectors = embed_images([a, b])
    return round(cosine(vectors[0], vectors[1]), 3) if vectors else None


# ---------------------------------------------------------------- text

TEXT_TASK = "text_embedding"
# Some embedding models are trained with task prefixes and match poorly without them (nomic-embed-text: model card,
# "search_document:" for stored passages, "search_query:" for the question). Found in 0.19.0 production validation.
TASK_PREFIXES = {"nomic-embed-text": {"document": "search_document: ", "query": "search_query: "}}


def _prefix(model_name: str, purpose: str) -> str:
    base = model_name.split(":", 1)[0]
    return (TASK_PREFIXES.get(base) or {}).get(purpose, "")


def text_embeddings(texts: list[str], purpose: str = "document") -> tuple[list[list[float]], str] | None:
    """(vectors, model id) from the configured local embedding model, or None (not configured / not pulled).
    purpose: "document" for stored passages, "query" for a search question."""
    if not texts:
        return None
    from app.ai.registry import AIRegistryError, get_provider, resolve_task

    try:
        task, candidates = resolve_task(TEXT_TASK)
    except AIRegistryError:
        return None
    for model in candidates:
        provider = get_provider(model.provider)
        embed = getattr(provider, "embed", None)
        if embed is None:
            continue
        try:
            prefix = _prefix(model.model_name, purpose)
            vectors = embed(model.model_name, [prefix + t for t in texts],
                            options={**model.default_options, **task.options})
        except Exception as exc:
            _log.info("Text embedding with %s unavailable: %s", model.id, exc)
            continue
        if vectors and len(vectors) == len(texts):
            return vectors, model.id
    return None
