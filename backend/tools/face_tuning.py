"""Phase 11 rework: tune how strongly an approved portrait holds a character's face without dictating the pose.

Re-renders chosen shots of a project with several face-adapter settings (same seed, same prompt) straight through
ComfyUI with CineForge's own graph builder, and writes one comparison sheet per shot. Nothing in the project changes:
no asset is created, no job recorded. Run on the workstation while CineForge is idle (it uses the GPU via ComfyUI).

    python -m tools.face_tuning --project 24 --shots P24-SB1-S01-03 P24-SB1-S01-04 --out data/test_output/face_tuning
"""

import argparse
import json
import os
import sqlite3
from pathlib import Path

from app.ai.providers.comfyui import ComfyUIProvider

VARIANTS = {   # name: (weight, start_at, end_at, weight_type)
    "A_w075_s000": (0.75, 0.0, 1.0, "linear"),
    "B_w075_s020": (0.75, 0.20, 1.0, "linear"),
    "C_w085_s030": (0.85, 0.30, 1.0, "linear"),
    "D_w085_easein": (0.85, 0.0, 1.0, "ease in"),
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", type=int, required=True)
    ap.add_argument("--shots", nargs="+", required=True)
    ap.add_argument("--home", default=os.path.join(os.environ.get("LOCALAPPDATA", ""), "CineForgeStudio"))
    ap.add_argument("--out", default="data/test_output/face_tuning")
    ap.add_argument("--comfy", default="http://127.0.0.1:8188")
    args = ap.parse_args()
    home, out = Path(args.home), Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(f"file:{home / 'database' / 'cineforge.db'}?mode=ro", uri=True)
    cfg = json.loads((home / "config" / "ai_providers.json").read_text(encoding="utf-8")) \
        if (home / "config" / "ai_providers.json").exists() else None
    model = next(m for m in (cfg or json.loads(Path("config/ai_providers.json").read_text(encoding="utf-8")))["models"]
                 if m["id"] == "juggernaut-xl")
    settings = dict(model["default_options"])
    comfy = ComfyUIProvider("comfyui", args.comfy, 600)
    results = {}
    for shot in args.shots:
        row = db.execute("select spec from assets where project_id=? and kind='image' and shot_id=? and status!='rejected' "
                         "order by variant limit 1", (args.project, shot)).fetchone()
        if row is None:
            print(f"{shot}: no image"); continue
        spec = json.loads(row[0])
        refs = spec.get("references") or []
        if not refs:
            print(f"{shot}: drawn without a portrait - nothing to tune"); continue
        images = [(home / "data" / r["relative_path"]).read_bytes() for r in refs]
        for name, (weight, start, end, wtype) in VARIANTS.items():
            tuned = {**spec, "references": [{**r, "weight": weight, "start_at": start, "end_at": end} if r.get("adapter") == "face"
                                            else r for r in refs]}
            s = json.loads(json.dumps(settings))
            s["reference"]["face"] = {**s["reference"]["face"], "weight_type": wtype}
            result = comfy.generate_image(tuned, model["model_name"], s, f"cineforge_tuning/{shot}_{name}",
                                          reference_images=images)
            path = out / f"{shot}_{name}.png"
            path.write_bytes(result["image"])
            results.setdefault(shot, []).append({"variant": name, "path": str(path), "ms": result["duration_ms"]})
            print(f"{shot} {name}: {result['duration_ms'] / 1000:.0f} s")
    (out / "results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
