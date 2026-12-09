"""
Voice Studio benchmark scoring (tools environment, CPU only - never touches the GPU).

    python evaluate.py --models <voice>\\models --bench <bench dir>

For every generated clip:
  * intelligibility: Whisper large-v3 (faster-whisper, int8, CPU) transcribes with the expected language forced;
    character error rate (CER) against the input text after Unicode NFC, lower-casing and removing punctuation
    and spaces. Code-mixed lines are scored too, but Whisper may write English words in Devanagari/Gujarati
    script (or the reverse), which inflates CER: those numbers are indicative only.
  * language check: Whisper's own language detection on the clip (is "Gujarati" really Gujarati speech?).
  * identity: ECAPA-TDNN (SpeechBrain, VoxCeleb) cosine similarity between the clip and its reference.
    Scale: the same script compares the three references (three different speakers) with each other.
  * signal: clipping (samples at full scale), leading/trailing silence.
Human listening remains the acceptance test; these numbers rank engines, they do not certify quality.
"""
import argparse
import json
import re
import sys
import unicodedata
import wave
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


def norm(s: str) -> str:
    s = unicodedata.normalize("NFC", s).lower()
    s = "".join(ch for ch in s if not unicodedata.category(ch).startswith("P") and ch not in "।॥")
    return re.sub(r"\s+", "", s)


def lev(a: str, b: str) -> int:
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def cer(ref: str, hyp: str) -> float:
    r, h = norm(ref), norm(hyp)
    return round(lev(r, h) / max(1, len(r)), 4)


def read_wav(path: Path):
    import numpy as np
    with wave.open(str(path), "rb") as w:
        sr, n, ch = w.getframerate(), w.getnframes(), w.getnchannels()
        x = np.frombuffer(w.readframes(n), dtype="<i2").astype("float32") / 32768.0
    if ch > 1:
        x = x.reshape(-1, ch).mean(axis=1)
    return x, sr


def signal_checks(x, sr) -> dict:
    import numpy as np
    a = np.abs(x)
    thr = 10 ** (-40 / 20)
    idx = np.where(a > thr)[0]
    lead = idx[0] / sr if len(idx) else len(x) / sr
    trail = (len(x) - 1 - idx[-1]) / sr if len(idx) else 0.0
    return {"clipped_fraction": round(float((a >= 0.999).mean()), 6), "peak_dbfs": round(float(20 * np.log10(max(a.max(), 1e-9))), 2),
            "lead_silence_s": round(float(lead), 2), "trail_silence_s": round(float(trail), 2)}


def load16k(path: Path):
    """16 kHz mono float32 for Whisper. Decoded here (WAV) instead of by faster-whisper, whose PyAV decoder is
    incompatible with the installed PyAV version (open() got an unexpected keyword 'metadata_errors')."""
    import torch
    import torchaudio
    x, sr = read_wav(path)
    t = torch.from_numpy(x)[None]
    if sr != 16000:
        t = torchaudio.functional.resample(t, sr, 16000)
    return t[0].numpy()


class Ecapa:
    def __init__(self, src: Path):
        from speechbrain.inference.speaker import EncoderClassifier
        from speechbrain.utils.fetching import LocalStrategy
        save = Path(src).parent.parent / "cache" / "ecapa_eval"
        self.m = EncoderClassifier.from_hparams(source=str(src), savedir=str(save), run_opts={"device": "cpu"},
                                                local_strategy=LocalStrategy.COPY,
                                                overrides={"pretrained_path": Path(src).as_posix()})

    def emb(self, path: Path):
        import torch
        import torchaudio
        x, sr = read_wav(path)
        t = torch.from_numpy(x)[None]
        if sr != 16000:
            t = torchaudio.functional.resample(t, sr, 16000)
        with torch.no_grad():
            e = self.m.encode_batch(t).reshape(-1)
        return torch.nn.functional.normalize(e, dim=0)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", required=True)
    ap.add_argument("--bench", required=True)
    ap.add_argument("--threads", type=int, default=16)
    ap.add_argument("--only-tests", default="", help="re-check only these tests (comma list); writes scores_<tag>.json")
    ap.add_argument("--vad", action="store_true", help="VAD chunking (15 s): avoids Whisper stopping early on long clips")
    ap.add_argument("--tag", default="")
    a = ap.parse_args()
    from engines.base import manifest_path
    from faster_whisper import WhisperModel
    models = Path(a.models)
    bench = Path(a.bench)
    texts = json.loads((HERE / "bench_texts.json").read_text(encoding="utf-8"))
    asr = WhisperModel(str(manifest_path(models, "Systran/faster-whisper-large-v3")), device="cpu",
                       compute_type="int8", cpu_threads=a.threads)
    ecapa = Ecapa(manifest_path(models, "speechbrain/spkrec-ecapa-voxceleb"))
    refs_dir = bench / "references"
    ref_meta = json.loads((refs_dir / "references.json").read_text(encoding="utf-8"))
    ref_emb = {r: ecapa.emb(refs_dir / f"{r}.wav") for r in ref_meta}
    scale = {f"{x}~{y}": round(float((ref_emb[x] * ref_emb[y]).sum()), 3)
             for i, x in enumerate(ref_meta) for y in list(ref_meta)[i + 1:]}
    ref_asr = {}
    for r, m in ref_meta.items():
        segs, info = asr.transcribe(load16k(refs_dir / f"{r}.wav"), language=m["lang"], beam_size=5)
        hyp = " ".join(s.text for s in segs)
        ref_asr[r] = {"cer": cer(m["text"], hyp), "hyp": hyp}
    summary = {"reference_similarity_between_speakers": scale, "reference_asr": ref_asr, "engines": {}}
    for d in sorted(p for p in bench.iterdir() if p.is_dir() and (p / "results.json").exists()):
        res = json.loads((d / "results.json").read_text(encoding="utf-8"))
        scored = []
        for it in res["items"]:
            wav = d / f"{it['name']}.wav"
            t = texts["tests"][it["test"]]
            if a.only_tests and it["test"] not in a.only_tests.split(","):
                continue
            audio16 = load16k(wav)
            segs, _ = asr.transcribe(audio16, language=t["asr"], beam_size=5,
                                     **({"vad_filter": True, "chunk_length": 15} if a.vad else {}))
            hyp = " ".join(s.text for s in segs).strip()
            _, det = asr.transcribe(audio16, language=None, beam_size=1, without_timestamps=True)
            x, sr = read_wav(wav)
            sim = float((ecapa.emb(wav) * ref_emb[it["ref"]]).sum())
            row = {**it, "cer": cer(t["text"], hyp), "asr_text": hyp, "detected_lang": det.language,
                   "detected_prob": round(det.language_probability, 3), "speaker_sim": round(sim, 3),
                   **signal_checks(x, sr), "chars_per_s": round(len(t["text"]) / it["seconds"], 1) if it["seconds"] else None}
            scored.append(row)
            print(d.name, row["name"], "CER", row["cer"], "lang", row["detected_lang"], row["detected_prob"], "sim", row["speaker_sim"], flush=True)
        (d / (f"scores_{a.tag}.json" if a.tag else "scores.json")).write_text(json.dumps(scored, ensure_ascii=False, indent=2), encoding="utf-8")
        summary["engines"][d.name] = {"items": len(scored), "errors": res.get("errors", []), "load_s": res.get("load_s")}
    if not a.tag:
        (bench / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print("written", bench / "summary.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
