"""
Read-only checks of the RUNNING installed CineForge on its real storage root (plus setting the Voice Studio runtime
folder, which is installation configuration). Never creates projects, profiles or media.

    python tools\\v1_live_check.py --url http://127.0.0.1:38100 --root D:\\CinesaturnData --runtime <voice runtime>
        --out <evidence dir> [--tag first|restart]
"""
import argparse
import json
import sys
from pathlib import Path

import httpx

EXPECTED_VERSION = (Path(__file__).resolve().parents[2] / "VERSION").read_text(encoding="utf-8").strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True)
    ap.add_argument("--root", required=True)
    ap.add_argument("--runtime", default="")
    ap.add_argument("--out", required=True)
    ap.add_argument("--tag", default="first")
    a = ap.parse_args()
    res = []

    def rec(item, ok, detail=""):
        res.append({"item": item, "status": "PASS" if ok else "FAIL", "detail": detail})
        print(f"[{'PASS' if ok else 'FAIL'}] {item}: {detail}", flush=True)

    root = Path(a.root)
    with httpx.Client(base_url=a.url, timeout=120) as c:
        h = c.get("/api/health").json()
        rec("backend health reports 1.0.0", h.get("version") == EXPECTED_VERSION and h.get("status") == "healthy",
            f"{h.get('version')} {h.get('status')} schema {h.get('schema_revision')}")
        rec("database initialised (schema 0014)", h.get("schema_revision") == "0014_voice_studio" and (root / "database" / "cineforge.db").exists(),
            str(root / "database" / "cineforge.db"))
        wf = c.get("/api/workflows").json()
        rec("eight workflows appear", len(wf) == 8, ", ".join(w["name"] for w in wf))
        counts = {"projects": len(c.get("/api/projects").json()), "archived_projects": len(c.get("/api/projects", params={"include_archived": True}).json()),
                  "voice_profiles": len(c.get("/api/voice/profiles").json()), "audio_library": len(c.get("/api/voice/library").json()),
                  "assets": c.get("/api/assets").json()["total"], "backups": len(c.get("/api/system/backups").json())}
        rec("empty libraries (projects, voice profiles, audio, assets, backups)", not any(counts.values()), json.dumps(counts))
        media = [p for p in (root / "data").rglob("*") if p.is_file() and p.suffix.lower() in (".png", ".jpg", ".jpeg", ".mp4", ".mov", ".wav", ".mp3", ".webm")]
        rec("no generated films, images or audio in the data folder", not media, f"{len(media)} media files")
        paths = c.get("/api/system/paths").json()
        rec("storage paths on the configured root", str(root).lower() in json.dumps(paths).lower().replace("\\\\", "\\"),
            json.dumps(paths)[:400])
        if a.runtime:
            r = c.put("/api/voice/settings", json={"runtime_dir": a.runtime})
            rec("Voice Studio runtime folder set", r.status_code == 200, a.runtime)
        st = c.get("/api/voice/status").json()
        maya = next((e for e in st["engines"] if e["id"] == "maya2-native"), {})
        rec("Voice Studio available; voice model runtime discoverable", st["installed"] and maya.get("installed"),
            f"runtime {st['runtime_dir']}; data {st['data_dir']}; offered { {k: v['status'] for k, v in st['languages'].items()} }")
        rec("voice data on the configured root (not the system drive)", str(root).lower() in st["data_dir"].lower() and not st["data_on_system_drive"],
            st["data_dir"])
        prov = c.get("/api/ai/providers").json()
        plist = prov.get("providers", prov) if isinstance(prov, dict) else prov
        info = {p["id"]: (p.get("status") or (p.get("health") or {}).get("status")) for p in plist}
        rec("Ollama integration available", info.get("ollama") in ("online", "ok", "available"), json.dumps(info))
        rec("ComfyUI integration configured (online when started)", "comfyui" in info, f"comfyui: {info.get('comfyui')}")
        mode = c.get("/api/system/mode").json()
        rec("operating mode", mode.get("effective") in ("gpu", "standard"), f"{mode.get('effective')}: {mode.get('reason')}")
        caps = {x["feature"]: x["available"] for x in mode.get("capabilities", [])}
        rec("capabilities reported", bool(caps), json.dumps(caps)[:500])
    Path(a.out).mkdir(parents=True, exist_ok=True)
    (Path(a.out) / f"live_check_{a.tag}.json").write_text(json.dumps({"results": res}, indent=1, ensure_ascii=False), encoding="utf-8")
    return 0 if all(r["status"] == "PASS" for r in res) else 1


if __name__ == "__main__":
    sys.exit(main())
