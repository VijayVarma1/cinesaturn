"""Re-run layout, checks, version, approval and PNG export on the 10 acceptance designs (same artwork, new layout
rules), in the acceptance workspace only. Report: relayout.json and contact_sheet_2.jpg there."""
import json
import os
import sys
import time
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[3] / "backend"
WS = BACKEND / "data" / "test_output" / "poster_acceptance"
os.environ.update({
    "CINEFORGE_DATA_DIR": str(WS / "data"), "CINEFORGE_DATABASE_URL": f"sqlite:///{(WS / 'acceptance.db').as_posix()}",
    "CINEFORGE_BACKUP_DIR": str(WS / "backups"), "CINEFORGE_CONFIG_DIR": str(WS / "config"),
    "CINEFORGE_COMFYUI_AUTOSTART": "0", "CINEFORGE_IMAGE_MODEL_WATCH": "0"})
sys.path.insert(0, str(BACKEND))
from fastapi.testclient import TestClient  # noqa: E402
from PIL import Image  # noqa: E402

import main  # noqa: E402
from app.design import service  # noqa: E402

out, pngs = {}, []
with TestClient(main.app) as c:
    for d in sorted(c.get("/api/design").json(), key=lambda x: x["id"]):
        did = d["id"]
        full = c.get(f"/api/design/{did}").json()
        art = [a for a in full["artworks"] if a["status"] == "succeeded"][0]["id"]
        doc = c.post(f"/api/design/{did}/layout", json={"artwork_id": art}).json()["document"]
        q = c.post(f"/api/design/{did}/qa", json={}).json()
        v = c.post(f"/api/design/{did}/versions", json={"label": "layout rules v2"}).json()
        r = c.post(f"/api/design/{did}/versions/{v['id']}/review",
                   json={"decision": "approve", "acknowledge_qa": v["qa"]["counts"]["error"] > 0}).json()
        e = c.post(f"/api/design/{did}/export", json={"format": "png", "version_id": v["id"]}).json()
        pngs.append(service.folder(did) / e["file"])
        out[d["title"]] = {"text_layers": [l["name"] for l in doc["layers"] if l["type"] == "text"],
                           "headline_px": next(l["text"]["size"] for l in doc["layers"] if l["type"] == "text"),
                           "canvas": [doc["canvas"]["width"], doc["canvas"]["height"]], "qa": q["counts"],
                           "problems": [f["code"] for f in q["findings"] if f["level"] != "info"],
                           "version": v["number"], "approved": r.get("status"), "export_ok": e["details"]["verified"]["ok"]}
        print(d["title"], json.dumps(out[d["title"]], ensure_ascii=False), flush=True)
thumbs = []
for p in pngs:
    im = Image.open(p).convert("RGB")
    im.thumbnail((420, 420))
    thumbs.append(im)
sheet = Image.new("RGB", (5 * 430 + 10, 2 * 430 + 10), (24, 24, 28))
for i, im in enumerate(thumbs):
    sheet.paste(im, (10 + (i % 5) * 430 + (420 - im.width) // 2, 10 + (i // 5) * 430 + (420 - im.height) // 2))
sheet.save(WS / "contact_sheet_2.jpg", quality=88)
(WS / "relayout.json").write_text(json.dumps({"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "designs": out}, indent=1,
                                             ensure_ascii=False), encoding="utf-8")
print("DONE")
