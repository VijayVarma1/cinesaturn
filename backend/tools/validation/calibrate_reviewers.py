"""0.19.0 reviewer calibration on REAL frames and clips (read-only), against hand-set ground truth.

    python -m tools.validation.calibrate_reviewers --app-root <installed app storage> [--vision]

* Embedding reviewer (always): DINOv2 similarities, frame vs portrait, frame vs another character's portrait, frames
  of one character across shots, and every clip's samples vs its first frame. Thresholds are swept and reported
  with false positives / false negatives; nothing is tuned to make a test pass.
* Vision reviewer (--vision, needs Ollama + qwen2.5vl): the real clip check (start / most-changed / end) on every
  clip, so agreement and disagreement of the two reviewers are measured.
Reads the app database through a temporary COPY; writes only backend/data/test_output/validation_0190/.
"""

import argparse
import base64
import io
import json
import shutil
import sqlite3
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(BACKEND))
OUT = BACKEND / "data" / "test_output" / "validation_0190"
LABELS = json.loads((Path(__file__).with_name("labels_0190.json")).read_text(encoding="utf-8"))


def ffmpeg() -> str:
    from app.editing import ffmpeg as f
    tool = f.discover()
    return tool["path"] if tool.get("available") else "ffmpeg"


def sweep(pos: list[float], neg: list[float], thresholds, flag_below=True) -> list[dict]:
    """pos = values that SHOULD be flagged; neg = values that should not. Flag when value < t (flag_below)."""
    rows = []
    for t in thresholds:
        flag = (lambda v: v < t) if flag_below else (lambda v: v >= t)
        tp, fn = sum(flag(v) for v in pos), sum(not flag(v) for v in pos)
        fp, tn = sum(flag(v) for v in neg), sum(not flag(v) for v in neg)
        rows.append({"threshold": t, "true_pos": tp, "false_neg": fn, "false_pos": fp, "true_neg": tn})
    return rows


def stats(values: list[float]) -> dict:
    return {"n": len(values), "min": round(min(values), 3), "median": round(statistics.median(values), 3),
            "max": round(max(values), 3)} if values else {"n": 0}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--app-root", required=True)
    ap.add_argument("--vision", action="store_true")
    args = ap.parse_args(argv)
    root = Path(args.app_root)
    data = root / "data"
    tmp = Path(tempfile.mkdtemp(prefix="cf_cal_"))
    shutil.copy2(root / "database" / "cineforge.db", tmp / "app.db")
    db = sqlite3.connect(tmp / "app.db")
    path = {aid: data / rel for aid, rel in db.execute("select id, relative_path from assets")}

    from app.ai.embeddings import cosine, embed_images, status
    from app.video.review import CLIP_SIM_MIN, sample_times
    enc = status()
    if not enc["image_embedding"]:
        print("No image encoder installed:", enc["detail"])
        return 1
    report: dict = {"encoder": enc, "current_thresholds": {"CLIP_SIM_MIN": CLIP_SIM_MIN}}

    # ---------------------------------------------------------------- frames vs portraits
    vec = {}

    def v(aid):
        if aid not in vec:
            vec[aid] = embed_images([path[aid]])[0]
        return vec[aid]

    f24, f25 = LABELS["frames"]["24"], LABELS["frames"]["25"]
    refs = {"24": f24["reference"], "25": f25["reference"]}
    frames = {}
    for pid, lab in (("24", f24), ("25", f25)):
        other = refs["25" if pid == "24" else "24"]
        for cls in ("same_single", "extra_people", "no_person", "partial_body"):
            ids = lab[cls] if isinstance(lab[cls], list) else [int(k) for k in lab[cls]]
            for aid in ids:
                frames[aid] = {"project": pid, "class": cls, "own_portrait": round(cosine(v(aid), v(lab["reference"])), 3),
                               "other_portrait": round(cosine(v(aid), v(other)), 3)}
    same = [f for f in frames.values() if f["class"] == "same_single"]
    report["frame_vs_portrait"] = {
        cls: {"own": stats([f["own_portrait"] for f in frames.values() if f["class"] == cls]),
              "other_character": stats([f["other_portrait"] for f in frames.values() if f["class"] == cls])}
        for cls in ("same_single", "extra_people", "no_person", "partial_body")}
    report["identity_discrimination"] = {
        "same_single_frames_closer_to_own_portrait": sum(f["own_portrait"] > f["other_portrait"] for f in same),
        "of": len(same),
        "portrait_vs_portrait": round(cosine(v(refs["24"]), v(refs["25"])), 3)}
    # drift rule as implemented: flag 'different subject' when similarity < SIM_DIFFERENT
    report["drift_rule_sweep"] = {
        "should_flag(other character)": "frame of character A vs portrait of similar character B",
        "sweep": sweep([f["other_portrait"] for f in same], [f["own_portrait"] for f in same],
                       [0.2, 0.25, 0.3, 0.35, 0.4, 0.45, 0.5, 0.55, 0.6])}
    report["extra_people_vs_same_single_own_portrait"] = sweep(
        [f["own_portrait"] for f in frames.values() if f["class"] == "extra_people"],
        [f["own_portrait"] for f in same], [0.3, 0.4, 0.5, 0.6, 0.7])
    # same character across shots
    ids24 = f24["same_single"]
    pair = [cosine(v(a), v(b)) for i, a in enumerate(ids24) for b in ids24[i + 1:]]
    report["same_character_across_shots_p24"] = stats(pair)
    k = LABELS["frames"]["22"]
    report["p22_keeper_woman_vs_man"] = {
        "woman_vs_woman": round(cosine(v(k["keeper_as_old_woman"][0]), v(k["keeper_as_old_woman"][1])), 3),
        "woman_vs_man": [round(cosine(v(a), v(b)), 3) for a in k["keeper_as_old_woman"] for b in k["keeper_as_old_man"]]}
    report["frames"] = frames

    # ---------------------------------------------------------------- clips
    lab = LABELS["clips"]
    clips = {}
    tool = ffmpeg()
    for aid_s in list(lab["problem"]) + [str(a) for a in lab["clean"]]:
        aid = int(aid_s)
        secs = json.loads(db.execute("select spec from assets where id=?", (aid,)).fetchone()[0]).get("seconds") or 3
        times = sample_times(float(secs))
        files = []
        for n, t in enumerate(times):
            f = tmp / f"{aid}_{n:02d}.png"
            subprocess.run([tool, "-loglevel", "error", "-y", "-ss", f"{t:.3f}", "-i", str(path[aid]), "-frames:v", "1",
                            "-vf", "scale=640:-2", str(f)], check=True, stdin=subprocess.DEVNULL)
            files.append(f)
        vs = embed_images(files)
        sims = [round(cosine(vs[0], x), 3) for x in vs]
        worst = min(range(1, len(sims)), key=lambda i: sims[i])
        clips[aid] = {"truth": "problem" if aid_s in lab["problem"] else "clean", "times": times, "similarity": sims,
                      "min": sims[worst], "most_changed": worst, "files": [str(f) for f in files]}
    pos = [c["min"] for c in clips.values() if c["truth"] == "problem"]
    neg = [c["min"] for c in clips.values() if c["truth"] == "clean"]
    report["clip_min_similarity"] = {"problem": stats(pos), "clean": stats(neg)}
    report["clip_rule_sweep"] = sweep(pos, neg, [0.6, 0.65, 0.7, 0.75, 0.8, 0.85, 0.9, 0.92, 0.94, 0.96])

    if args.vision:
        from app.ai.base import ChatMessage
        from app.ai.registry import get_provider, resolve_task
        from app.video.review import CLIP_PROMPT, CLIP_SCHEMA, CLIP_SYSTEM, clip_flags
        from PIL import Image
        task, models = resolve_task("image_understanding")
        model = models[0]
        provider = get_provider(model.provider)

        def b64(p):
            im = Image.open(p).convert("RGB")
            im.thumbnail((768, 768))
            buf = io.BytesIO()
            im.save(buf, format="JPEG", quality=88)
            return base64.b64encode(buf.getvalue()).decode()
        for aid, c in clips.items():
            n = len(c["files"])
            mid = c["most_changed"] if c["most_changed"] not in (0, n - 1) else n // 2
            imgs = [b64(c["files"][i]) for i in (0, mid, n - 1)]
            try:
                r = provider.generate_text(model.model_name, [ChatMessage("system", CLIP_SYSTEM),
                                                              ChatMessage("user", CLIP_PROMPT, images=imgs)],
                                           json_schema=CLIP_SCHEMA, options={**model.default_options, "temperature": 0},
                                           think=model.think, keep_alive=model.keep_alive)
                c["vision_answer"] = r.data
                c["vision_flags"] = clip_flags(r.data or {}, None)[0]
            except Exception as exc:
                c["vision_error"] = str(exc)[:300]
        for c in clips.values():
            c["vision_flagged"] = bool(c.get("vision_flags"))
            c["embedding_flagged"] = c["min"] < CLIP_SIM_MIN
        def table(key):
            return {"true_pos": sum(c[key] for c in clips.values() if c["truth"] == "problem"),
                    "false_neg": sum(not c[key] for c in clips.values() if c["truth"] == "problem"),
                    "false_pos": sum(c[key] for c in clips.values() if c["truth"] == "clean"),
                    "true_neg": sum(not c[key] for c in clips.values() if c["truth"] == "clean")}
        report["vision_reviewer"] = table("vision_flagged")
        report["embedding_reviewer_at_current_threshold"] = table("embedding_flagged")
        report["agreement"] = {"agree": sum(c["vision_flagged"] == c["embedding_flagged"] for c in clips.values()),
                               "contested": [a for a, c in clips.items() if c["vision_flagged"] != c["embedding_flagged"]],
                               "of": len(clips)}
    for c in clips.values():
        c.pop("files", None)
    report["clips"] = clips
    OUT.mkdir(parents=True, exist_ok=True)
    name = "calibration_vision.json" if args.vision else "calibration_embedding.json"
    (OUT / name).write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: report[k] for k in report if k not in ("frames", "clips")}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
