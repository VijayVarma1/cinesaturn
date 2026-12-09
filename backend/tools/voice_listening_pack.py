"""
Build the human acceptance (listening) package from an acceptance run's database and data folder.

    python tools\\voice_listening_pack.py --run <acceptance out dir> --bench <bench dir> --out <pack dir>

Writes <pack>/README.md (what to listen to and for), samples/*.wav (copies; originals untouched), references/*.wav,
FEEDBACK.csv (one row per sample to fill in), LANGUAGE_DECISIONS.md (the per-language sign-off form).
Nothing here marks any voice or language as human-approved: that only happens when a listener fills the forms and
the owner records the decision (docs/voice-studio/ACCEPTANCE_REPORT.md).
"""
import argparse
import csv
import json
import shutil
import sqlite3
from pathlib import Path

NAMES = {"en": "English", "hi": "Hindi", "gu": "Gujarati"}
LISTEN_FOR = {
    "en": "Every word present and in order; natural pauses at commas and full stops; numbers read correctly; no robotic or metallic sound.",
    "hi": "Correct Hindi pronunciation (matras, nasal sounds, ड़/ढ़); natural Hindi rhythm; English loanwords sound natural; every word present.",
    "gu": "It must be GUJARATI speech, not Hindi-accented reading: Gujarati vowels and endings (છે, છીએ, ળ); natural rhythm; every word present.",
}
MIX_NOTE = "Code-switched line: English words (meeting, safety procedure, helmet …) should sound English, the rest in the main language, with smooth changes."
STATUS_NOW = {"en": "supported (automatic checks) — human validation PENDING",
              "hi": "supported (automatic checks) — human validation PENDING",
              "gu": "EXPERIMENTAL — stays experimental until a Gujarati-speaking listener approves naturalness, pronunciation and long-form output"}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--bench", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    run, out = Path(a.run), Path(a.out)
    (out / "samples").mkdir(parents=True, exist_ok=True)
    (out / "references").mkdir(exist_ok=True)
    db = sqlite3.connect(run / "acceptance.db")
    db.row_factory = sqlite3.Row
    profiles = {r["id"]: dict(r) for r in db.execute("select * from voice_studio_profiles")}
    refs = {r["id"]: dict(r) for r in db.execute("select * from voice_studio_references")}
    voice_root = run / "data" / "voice_studio"
    bench_refs = json.loads((Path(a.bench) / "references" / "references.json").read_text(encoding="utf-8"))
    for key, meta in bench_refs.items():
        shutil.copy2(Path(a.bench) / "references" / f"{key}.wav", out / "references" / f"{key}_{meta['voice']}.wav")
    rows, n = [], 0
    for g in db.execute("select * from voice_studio_assets where status='ready' and final_path is not null order by id"):
        g = dict(g)
        settings = json.loads(g["settings"])
        segs = json.loads(g["segments"])
        prof = profiles.get(g["profile_id"]) or {}
        ref = refs.get(settings.get("reference_id")) or {}
        n += 1
        stem = "".join(ch if ch.isalnum() else "_" for ch in (g["title"] or "sample").split(" (")[0])[:30].strip("_")
        name = f"{n:02d}_{g['language']}_{stem}.wav"
        shutil.copy2(voice_root / g["final_path"], out / "samples" / name)
        mixed = any(w.isascii() and w.isalpha() for w in g["text"].split()) and g["language"] != "en"
        rows.append({"file": f"samples/{name}", "language": NAMES.get(g["language"], g["language"]), "lang": g["language"],
                     "voice_profile": prof.get("name", "?"), "speaker": prof.get("speaker_name", "?"),
                     "reference": f"{NAMES.get(ref.get('language'), ref.get('language'))} reference ({ref.get('duration_s', 0):.1f} s)",
                     "cross_language": bool(settings.get("cross_language_reference")),
                     "engine": f"{g['engine_id']} ({g['model_revision']})", "segments": len(segs),
                     "settings": f"gap {settings.get('gap_s')} s, paragraph gap {settings.get('paragraph_gap_s')} s, controls {settings.get('controls') or 'default'}",
                     "seconds": round(g["duration_s"], 1), "text": g["text"],
                     "listen_for": LISTEN_FOR.get(g["language"], "") + (" " + MIX_NOTE if mixed else "")
                     + (" Cross-language: the voice should still sound like the same person." if settings.get("cross_language_reference") else "")})
    # long-form and repeat takes from the benchmark (same engine, same references)
    texts = json.loads((Path(__file__).resolve().parents[1] / "voice_runtime" / "bench_texts.json").read_text(encoding="utf-8"))["tests"]
    bench_dir = Path(a.bench) / "maya2-native_cuda"
    results = {i["name"]: i for i in json.loads((bench_dir / "results.json").read_text(encoding="utf-8"))["items"]}
    for name in ("ref_gu__gu_long__s1", "ref_hi__gu_long__s1", "ref_hi__hi_long__s1", "ref_en__en_long__s1",
                 "ref_en__hi_long__s1", "ref_gu__gu_short__s2", "ref_hi__en_gu_mix__s1"):
        it = results.get(name)
        if not it:
            continue
        ref_key, test, _seed = name.split("__")
        n += 1
        fname = f"{n:02d}_{it['lang']}_bench_{test}_{ref_key}.wav"
        shutil.copy2(bench_dir / f"{name}.wav", out / "samples" / fname)
        cross = not ref_key.endswith(it["lang"])
        rows.append({"file": f"samples/{fname}", "language": NAMES[it["lang"]], "lang": it["lang"],
                     "voice_profile": f"benchmark voice {bench_refs[ref_key]['voice']}", "speaker": "Maya built-in (synthetic)",
                     "reference": f"{NAMES[bench_refs[ref_key]['lang']]} reference ({bench_refs[ref_key]['seconds']} s)",
                     "cross_language": cross, "engine": "maya2-native (benchmark run)", "segments": 1,
                     "settings": f"seed {it['seed']}, whole text in one request", "seconds": it["seconds"], "text": texts[test]["text"],
                     "listen_for": LISTEN_FOR[it["lang"]] + (" " + MIX_NOTE if "mix" in test else "")
                     + (" LONG TEXT: check that no sentence is missing or repeated." if "long" in test else "")
                     + (" Cross-language: the voice should still sound like the same person." if cross else "")})
    md = ["# Voice Studio — human acceptance package", "",
          "Listen to every sample with headphones. Compare each with the reference clip of its voice (`references/`). "
          "Record what you hear in `FEEDBACK.csv` (one row per sample) and sign the per-language decision in "
          "`LANGUAGE_DECISIONS.md`. The voices are Maya 2 Native's licensed synthetic voices, used only to test the "
          "software; a test with your own voice comes next (USER_GUIDE.md).", "",
          "## Current status (before human review)", ""]
    md += [f"- **{NAMES[k]}**: {v}" for k, v in STATUS_NOW.items()]
    md += ["", "## Samples", ""]
    for r in rows:
        md += [f"### `{r['file']}` — {r['language']}{' (cross-language)' if r['cross_language'] else ''}",
               f"- Voice profile: {r['voice_profile']} ({r['speaker']}); conditioned on: {r['reference']}",
               f"- Engine: {r['engine']}; {r['segments']} segment(s); {r['seconds']} s; {r['settings']}",
               f"- Source text: {r['text']}", f"- Listen for: {r['listen_for']}", ""]
    md += ["## Scale used in FEEDBACK.csv", "",
           "pronunciation / naturalness: 1 = wrong or unusable, 2 = poor, 3 = acceptable with flaws, 4 = good, 5 = like a native speaker. "
           "same_voice: yes / no / unsure (compared with the reference). decision: accept / reject.", ""]
    (out / "README.md").write_text("\n".join(md), encoding="utf-8")
    with open(out / "FEEDBACK.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["file", "language", "voice_profile", "listener_name", "listener_fluency_in_language", "every_word_present (y/n)",
                    "missing_or_extra_words", "pronunciation_1to5", "naturalness_1to5", "same_voice_as_reference (yes/no/unsure)",
                    "right_language (y/n)", "artefacts (clicks, robotic, cut-off)", "decision (accept/reject)", "comments"])
        for r in rows:
            w.writerow([r["file"], r["language"], r["voice_profile"]] + [""] * 11)
    dec = ["# Voice Studio — per-language human decision", "",
           "Fill in after listening. CineForge changes a language's status only when this form is completed and the owner "
           "records it (no automatic approval).", ""]
    for k in ("en", "hi", "gu"):
        dec += [f"## {NAMES[k]}", f"- Status now: {STATUS_NOW[k]}", "- Listener (name, fluency): ",
                "- Naturalness acceptable? (yes / no): ", "- Pronunciation acceptable? (yes / no): ",
                "- Long-form output complete and natural? (yes / no): ",
                "- Voice identity kept? (yes / no): ", "- Decision (supported / experimental / unsupported): ", "- Date and signature: ", ""]
    dec += ["Gujarati stays **experimental** until a Gujarati-speaking listener approves naturalness, pronunciation and long-form output."]
    (out / "LANGUAGE_DECISIONS.md").write_text("\n".join(dec) + "\n", encoding="utf-8")
    print(f"{len(rows)} samples -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
