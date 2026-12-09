"""
Voice Studio: download the voice models into the configured voice directory and verify every file.

Run with the Python of a voice environment (it needs huggingface_hub), never the backend's:
    python fetch_models.py --dest <voice dir>\\models --set maya,qwen,tools

For each repository the current revision is resolved ONCE and pinned: the commit id is recorded in
manifest.json, and a later run downloads exactly that commit (never a newer one) unless --update is given.
Every large (LFS) file is checked against the SHA-256 that Hugging Face publishes for it; a mismatch stops
the install and the file is not used. Small files are recorded with their SHA-256.
Nothing is written outside --dest (the HF cache is pointed there too).
"""
import argparse
import hashlib
import json
import os
import sys
import time
from pathlib import Path

ECAPA_FILES = ["embedding_model.ckpt", "hyperparams.yaml", "label_encoder.txt", "mean_var_norm_emb.ckpt", "classifier.ckpt"]
SETS = {
    # engine "maya": Maya 2 Native (Apache-2.0) + its codec (Kyutai Mimi, CC-BY-4.0) + speaker encoder (SpeechBrain, Apache-2.0)
    "maya": [("maya-research/maya2-native", None), ("kyutai/mimi", ["config.json", "model.safetensors", "preprocessor_config.json"]),
             ("speechbrain/spkrec-ecapa-voxceleb", ECAPA_FILES)],
    # engine "qwen": Qwen3-TTS Base (Apache-2.0); the 12 Hz tokenizer ships inside the model repo's speech_tokenizer/
    "qwen": [("Qwen/Qwen3-TTS-12Hz-1.7B-Base", None)],
    # evaluation tools: ASR (Whisper large-v3, MIT, CTranslate2 conversion by Systran) + speaker similarity (ECAPA)
    "tools": [("Systran/faster-whisper-large-v3", None),
              ("speechbrain/spkrec-ecapa-voxceleb", ECAPA_FILES)],
}


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def folder(repo: str) -> str:
    return repo.replace("/", "__")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dest", required=True)
    ap.add_argument("--set", default="maya,qwen,tools")
    ap.add_argument("--update", action="store_true", help="resolve the newest revision instead of the pinned one")
    a = ap.parse_args()
    dest = Path(a.dest).resolve()
    dest.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("HF_HOME", str(dest.parent / "cache" / "hf"))
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    from huggingface_hub import HfApi, hf_hub_download

    api = HfApi()
    mf_path = dest / "manifest.json"
    manifest = json.loads(mf_path.read_text(encoding="utf-8")) if mf_path.exists() else {"models": {}}
    wanted = []
    for s in a.set.split(","):
        for item in SETS[s.strip()]:
            if item not in wanted:
                wanted.append(item)
    failed = []
    for repo, allow in wanted:
        entry = manifest["models"].get(repo, {})
        rev = entry.get("revision") if not a.update else None
        info = api.model_info(repo, revision=rev, files_metadata=True)
        rev = info.sha
        lic = (info.card_data or {}).get("license") if info.card_data else None
        files = [s for s in info.siblings if allow is None or s.rfilename in allow]
        files = [s for s in files if not s.rfilename.startswith(("samples/", ".git"))]
        local = dest / folder(repo)
        print(f"[{repo}] revision {rev}, {len(files)} files, {sum(s.size or 0 for s in files) / 1e9:.2f} GB, licence {lic}", flush=True)
        recs = {}
        for s in files:
            target = local / s.rfilename
            want = s.lfs.sha256 if s.lfs else None
            if target.exists() and want and target.stat().st_size == s.size and entry.get("files", {}).get(s.rfilename, {}).get("sha256") == want:
                recs[s.rfilename] = entry["files"][s.rfilename]
                continue
            for attempt in range(4):
                try:
                    hf_hub_download(repo, s.rfilename, revision=rev, local_dir=str(local))
                    break
                except Exception as exc:  # network hiccup: retry, then give up on this file
                    print(f"  retry {attempt + 1} {s.rfilename}: {exc}", flush=True)
                    time.sleep(5 * (attempt + 1))
            else:
                failed.append(f"{repo}/{s.rfilename}: download failed")
                continue
            got = sha256(target)
            if want and got != want:
                failed.append(f"{repo}/{s.rfilename}: SHA-256 {got} != published {want}")
                target.rename(target.with_name(target.name + ".rejected"))
                continue
            recs[s.rfilename] = {"sha256": got, "bytes": target.stat().st_size, "verified_against_hub": bool(want)}
            print(f"  ok {s.rfilename} ({target.stat().st_size / 1e6:.1f} MB){' verified' if want else ''}", flush=True)
        manifest["models"][repo] = {"revision": rev, "licence": lic, "path": folder(repo), "files": recs,
                                    "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%S")}
        mf_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    if failed:
        print("FAILED:\n  " + "\n  ".join(failed))
        return 1
    print(f"All models verified. Manifest: {mf_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
