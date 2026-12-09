"""
Local transcription for Voice Studio (tools environment, CPU, offline). Never sends audio anywhere.

    python transcribe.py --models <dir> --wav <file> [--lang hi]   ->  JSON on stdout
Whisper large-v3 (faster-whisper, int8). The result is a draft: the user confirms or corrects it, because the
reference transcript must match the recording exactly.
"""
import argparse
import json
import sys
import unicodedata
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", required=True)
    ap.add_argument("--wav", required=True)
    ap.add_argument("--lang")
    ap.add_argument("--threads", type=int, default=8)
    a = ap.parse_args()
    from engines.base import manifest_path
    from faster_whisper import WhisperModel
    m = WhisperModel(str(manifest_path(Path(a.models), "Systran/faster-whisper-large-v3")), device="cpu",
                     compute_type="int8", cpu_threads=a.threads)
    from evaluate import load16k  # WAV decoded here; faster-whisper's PyAV decoder is incompatible with this PyAV
    segs, info = m.transcribe(load16k(Path(a.wav)), language=a.lang or None, beam_size=5, vad_filter=True)
    text = unicodedata.normalize("NFC", " ".join(s.text.strip() for s in segs).strip())
    sys.stdout.buffer.write(json.dumps({"text": text, "language": info.language,
                                        "language_probability": round(info.language_probability, 3)},
                                       ensure_ascii=False).encode("utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
