"""0.19.0 production validation probe - run on the Windows workstation (real Ollama, real CPU).

Uses a TEMPORARY database and data folder; never touches backend/cineforge.db, backend/data or the installed app.
Records every outbound connection the process opens, so "no external API calls" is measured, not assumed.
Writes backend/data/test_output/validation_0190/probe.json.

    python -m tools.validation.probe_0190
"""

import json
import os
import platform
import socket
import sys
import tempfile
import time
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[2]
OUT = BACKEND / "data" / "test_output" / "validation_0190"
TMP = Path(tempfile.mkdtemp(prefix="cf_probe_"))
os.environ["CINEFORGE_DATA_DIR"] = str(TMP / "data")
os.environ["CINEFORGE_DATABASE_URL"] = f"sqlite:///{(TMP / 'probe.db').as_posix()}"
os.environ.setdefault("CINEFORGE_EMBEDDING_DIR", str(BACKEND.parent / "ai-engine" / "models" / "embeddings"))
sys.path.insert(0, str(BACKEND))

CONNECTIONS: list[str] = []
_orig = socket.create_connection


def _record(address, *args, **kwargs):
    CONNECTIONS.append(f"{address[0]}:{address[1]}")
    return _orig(address, *args, **kwargs)


socket.create_connection = _record

PAGES = [  # one topic per page, so page references and ranking are both tested
    "Summary. A fitter suffered a scald to his left forearm when hot condensate escaped. He was treated on site "
    "and returned to work after two days of restricted duties.",
    "Sequence of events. At 09:15 the flange on line 4 was unbolted while the line still held pressure. The "
    "gasket gave way and condensate sprayed across the platform.",
    "Root cause. The permit to work did not require a pressure check before breaking containment, and the gauge on "
    "line 4 had been removed for calibration.",
    "Recommendations. Add a zero-energy verification step to every permit that breaks containment, and fit a "
    "permanent double block and bleed on line 4.",
]
EXPECT = {"keyword: exact words": ("permit pressure check", 3),
          "semantic: burn (not in the text)": ("burn injury to the arm", 1),
          "semantic: isolation (synonym)": ("isolate the energy source before opening equipment", 4),
          "semantic: timeline": ("what happened first, in order", 2)}


def docx(pages: list[str]) -> bytes:
    import io

    from docx import Document
    from docx.enum.text import WD_BREAK
    d = Document()
    for i, text in enumerate(pages):
        d.add_paragraph(text)
        if i + 1 < len(pages):
            d.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def main() -> int:
    result: dict = {"machine": {"platform": platform.platform(), "python": sys.version.split()[0],
                                "processor": platform.processor(), "cpus": os.cpu_count()}}
    from app.ai import embeddings

    # ---------------------------------------------------------------- image encoder
    t0 = time.perf_counter()
    status = embeddings.status()
    result["image_encoder"] = {**status, "load_seconds": round(time.perf_counter() - t0, 2)}
    folder = Path(status["folder"])
    meta = folder / embeddings.META_FILE
    if meta.exists():
        result["image_encoder"]["meta"] = json.loads(meta.read_text(encoding="utf-8-sig"))
    if status["image_embedding"]:
        import onnxruntime
        from PIL import Image
        result["image_encoder"]["onnxruntime"] = onnxruntime.__version__
        result["image_encoder"]["providers"] = embeddings.image_embedder().session.get_providers()
        imgs = []
        for i, colour in enumerate([(200, 40, 40), (40, 200, 40), (40, 40, 200), (200, 200, 40)] * 2):
            p = TMP / f"probe_{i}.png"
            Image.new("RGB", (832, 480), colour).save(p)
            imgs.append(p)
        embeddings.embed_images(imgs[:1])                              # warm-up
        t0 = time.perf_counter()
        vecs = embeddings.embed_images(imgs)
        result["image_encoder"]["cpu_ms_per_image"] = round((time.perf_counter() - t0) * 1000 / len(imgs), 1)
        result["image_encoder"]["dims"] = len(vecs[0])
        result["image_encoder"]["same_colour_similarity"] = round(embeddings.cosine(vecs[0], vecs[4]), 3)

    # ---------------------------------------------------------------- text embeddings (Ollama, local)
    t0 = time.perf_counter()
    emb = embeddings.text_embeddings(["a scald from hot condensate"], "query")
    result["text_embedding"] = {"available": emb is not None,
                                "seconds": round(time.perf_counter() - t0, 2),
                                "model": emb[1] if emb else None, "dims": len(emb[0][0]) if emb else None}

    # ---------------------------------------------------------------- search through the real API, temp DB
    from fastapi.testclient import TestClient

    import main as app_main
    with TestClient(app_main.app) as client:     # runs startup: migrations on the temporary database
        pid = client.post("/api/projects", json={"title": "[VALIDATION] 0.19.0 search probe"}).json()["id"]
        r = client.post(f"/api/projects/{pid}/documents", data={"role": "source_document"},
                        files={"file": ("steam_line_report.docx", docx(PAGES),
                                        "application/vnd.openxmlformats-officedocument.wordprocessingml.document")})
        result["upload_status"] = r.status_code
        from app.search.service import embed_missing
        result["passages_embedded"] = embed_missing(pid)
        searches = {}
        for name, (q, page) in EXPECT.items():
            t0 = time.perf_counter()
            body = client.get(f"/api/projects/{pid}/search", params={"q": q}).json()
            top = body.get("results", [])
            searches[name] = {"query": q, "expected_page": page, "mode": body.get("mode"),
                              "top_page": top[0]["page"] if top else None,
                              "correct": bool(top) and top[0]["page"] == page,
                              "seconds": round(time.perf_counter() - t0, 2), "notes": body.get("notes"),
                              "top": [{k: x[k] for k in ("filename", "page", "matched_by")} | {"text": x["text"][:120]}
                                      for x in top[:3]]}
        result["search"] = searches
        result["embedding_status_endpoint"] = client.get("/api/ai/embeddings").json()

    hosts = sorted(set(CONNECTIONS))
    result["outbound_connections"] = hosts
    result["only_local_connections"] = all(h.split(":")[0] in ("127.0.0.1", "localhost", "::1", "testserver")
                                           for h in hosts)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "probe.json").write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
