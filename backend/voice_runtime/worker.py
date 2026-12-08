"""
Voice Studio worker: serves ONE voice engine to the CineForge backend over HTTP on 127.0.0.1.

    <env>\\python.exe worker.py --engine maya2-native --models <dir> --port 0 --token-file <file> --parent-pid <pid>

* Binds 127.0.0.1 only. Every request must carry the per-start token (X-Voice-Token); the token is written by
  the backend to a file only it can read and is never logged.
* One request is processed at a time (GPU work is serial).
* Writes the chosen port to <token-file>.port once listening.
* Exits on POST /shutdown, or when the parent backend process is gone (checked every 2 s).
* Logs ids and timings only - never audio, never the text being spoken.
Runs in an isolated voice environment; it does not import anything from the backend.
"""
import argparse
import json
import os
import sys
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from engines import make  # noqa: E402
from engines.base import EngineError  # noqa: E402

LOCK = threading.Lock()
STATE = {"engine": None, "token": "", "stop": False, "last_error": None}


def parent_alive(pid: int) -> bool:
    if pid <= 0:
        return True
    if os.name == "nt":
        import ctypes
        k = ctypes.windll.kernel32
        h = k.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        code = ctypes.c_ulong()
        ok = k.GetExitCodeProcess(h, ctypes.byref(code))
        k.CloseHandle(h)
        return bool(ok) and code.value == 259  # STILL_ACTIVE
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


class Handler(BaseHTTPRequestHandler):
    server_version = "CineForgeVoice/1"

    def log_message(self, fmt, *args):  # no request logging (paths only would be fine, but keep it silent)
        return

    def _send(self, code: int, body: dict):
        data = json.dumps(body).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _auth(self) -> bool:
        if self.client_address[0] != "127.0.0.1" or self.headers.get("X-Voice-Token", "") != STATE["token"]:
            self._send(403, {"error": "forbidden"})
            return False
        return True

    def do_GET(self):
        if not self._auth():
            return
        eng = STATE["engine"]
        if self.path == "/health":
            self._send(200, {**eng.health_check(), "pid": os.getpid(), "last_error": STATE["last_error"]})
        elif self.path == "/capabilities":
            self._send(200, {"engine": eng.name, "languages": eng.supported_languages(), **eng.get_capabilities()})
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self):
        if not self._auth():
            return
        try:
            n = int(self.headers.get("Content-Length", "0"))
            if n > 1_000_000:
                return self._send(413, {"error": "request too large"})
            body = json.loads(self.rfile.read(n) or b"{}")
        except ValueError:
            return self._send(400, {"error": "invalid JSON"})
        eng = STATE["engine"]
        try:
            with LOCK:
                if self.path == "/load":
                    t = time.perf_counter()
                    eng.load()
                    return self._send(200, {"loaded": True, "load_s": round(time.perf_counter() - t, 2)})
                if self.path == "/prepare_reference":
                    return self._send(200, eng.prepare_reference(body["key"], body["wav"], body["transcript"], body["lang"]))
                if self.path == "/generate":
                    return self._send(200, eng.generate_speech(body["text"], body["lang"], body["reference_key"],
                                                               body.get("settings") or {}, body["out_wav"]))
                if self.path == "/unload":
                    eng.unload()
                    return self._send(200, {"loaded": False})
                if self.path == "/shutdown":
                    STATE["stop"] = True
                    eng.unload()
                    self._send(200, {"stopping": True})
                    threading.Thread(target=self.server.shutdown, daemon=True).start()
                    return None
            return self._send(404, {"error": "not found"})
        except EngineError as exc:
            STATE["last_error"] = exc.code
            return self._send(422, {"error": exc.message, "code": exc.code})
        except KeyError as exc:
            return self._send(400, {"error": f"missing field {exc}"})
        except Exception as exc:  # engine failure: report the type and message, never the request text
            STATE["last_error"] = type(exc).__name__
            sys.stderr.write(traceback.format_exc()[-4000:])
            return self._send(500, {"error": f"{type(exc).__name__}: {str(exc)[:500]}", "code": "engine_error"})


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", required=True)
    ap.add_argument("--models", required=True)
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--port", type=int, default=0)
    ap.add_argument("--token-file", required=True)
    ap.add_argument("--parent-pid", type=int, default=0)
    a = ap.parse_args()
    tf = Path(a.token_file)
    STATE["token"] = tf.read_text(encoding="utf-8").strip()
    if len(STATE["token"]) < 32:
        print("token too short", file=sys.stderr)
        return 2
    STATE["engine"] = make(a.engine, Path(a.models), a.device)
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    tf.with_name(tf.name + ".port").write_text(str(srv.server_address[1]), encoding="utf-8")

    def watchdog():
        while not STATE["stop"]:
            time.sleep(2)
            if not parent_alive(a.parent_pid):
                STATE["stop"] = True
                try:
                    STATE["engine"].unload()
                finally:
                    srv.shutdown()

    threading.Thread(target=watchdog, daemon=True).start()
    print(f"voice worker {a.engine} on 127.0.0.1:{srv.server_address[1]} pid {os.getpid()}", flush=True)
    srv.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
