"""
Cinesaturn - desktop backend launcher (Phase 9).

This is the entry point of the packaged backend (cineforge-backend.exe). The desktop shell starts it; it can also be
run by hand for administration. Development keeps using `uvicorn main:app`.

    cineforge-backend serve [--port N] [--watch-stdin] [--parent-pid PID]   start the local service (default)
    cineforge-backend paths                                                  show where data is kept (JSON)
    cineforge-backend check                                                  configuration and runtime checks (JSON)
    cineforge-backend relocate --to D:\\CineForgeData                         copy all data to a new folder and use it
    cineforge-backend rollback-location                                      go back to the folder used before relocate
    cineforge-backend restore <backup.zip> [--apply]                         verify / restore a studio backup
    cineforge-backend version

Storage root, in order of precedence: --home, CINEFORGE_HOME, a portable.flag file next to the executable
(data in <exe folder>\\CineForgeData), the location saved by `relocate`, then %LOCALAPPDATA%\\CineForgeStudio.

Safety: binds to 127.0.0.1 only; one backend per storage root (OS file lock); refuses foreign Host headers;
nothing is ever deleted except this launcher's own temporary files older than a day.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import socket
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

APP_FOLDER = "CineForgeStudio"
DEFAULT_PORT = 38100
PORT_RANGE = 50
READY = "CINEFORGE_READY"
FAILED = "CINEFORGE_FAILED"
EXIT_FAILED, EXIT_RUNNING, EXIT_PORTS = 2, 3, 4
TAURI_ORIGINS = ["http://tauri.localhost", "https://tauri.localhost", "tauri://localhost"]
SUBDIRS = ("database", "data", "backups", "config", "temp", "runtime")
LAYOUT_SKIP = {"runtime", "temp"}   # never copied by relocate


# ---------------------------------------------------------------- locations

def program_dir() -> Path:
    return Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent


def bundle_dir() -> Path:
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))


def pointer_file() -> Path:
    from app.portability.paths import storage_pointer_file   # same location as 1.0.0 (LOCALAPPDATA or ~/.local/share)
    return storage_pointer_file()


def resolve_root(cli_home: str | None = None) -> tuple[Path, str]:
    if cli_home:
        return Path(cli_home).expanduser().resolve(), "command line"
    if os.environ.get("CINEFORGE_HOME"):
        return Path(os.environ["CINEFORGE_HOME"]).expanduser().resolve(), "CINEFORGE_HOME"
    if (program_dir() / "portable.flag").exists():
        return program_dir() / "CineForgeData", "portable"
    pointer = pointer_file()
    if pointer.exists():
        try:
            root = json.loads(pointer.read_text(encoding="utf-8"))["root"]
            return Path(root), "saved location"
        except (OSError, ValueError, KeyError):
            pass
    return pointer.parent, "default"


def layout(root: Path) -> dict[str, Path]:
    return {name: root / name for name in SUBDIRS} | {"settings": root / "settings.json",
                                                      "db": root / "database" / "cineforge.db"}


def read_settings(root: Path) -> dict:
    defaults = {"mode": "auto", "offline": False, "port": DEFAULT_PORT, "models_dir": None}
    path = layout(root)["settings"]
    try:
        return defaults | json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return defaults


def prepare(root: Path) -> dict[str, Path]:
    """Create the folder layout and copy default settings files that do not exist yet (never overwrites)."""
    paths = layout(root)
    for name in SUBDIRS:
        paths[name].mkdir(parents=True, exist_ok=True)
    if not paths["settings"].exists():
        paths["settings"].write_text(json.dumps(read_settings(root), indent=2), encoding="utf-8")
    refresh_defaults(bundle_dir() / "config", paths["config"])
    return paths


def _sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def refresh_defaults(defaults: Path, target_dir: Path) -> list[str]:
    """Copy default settings files that are missing. A file that is byte-identical to a default shipped by an
    earlier version (so the user never edited it) is updated to the new default; the old file is kept beside it.
    An edited file is never touched. Returns the names that were updated."""
    if not defaults.exists():
        return []
    try:
        previous = json.loads((defaults / "previous_defaults.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        previous = {}
    updated = []
    for f in sorted(defaults.glob("*.json")):
        if f.name == "previous_defaults.json":
            continue
        target = target_dir / f.name
        if not target.exists():
            shutil.copy2(f, target)
            continue
        current = target.read_bytes()
        if current == f.read_bytes() or _sha_bytes(current) not in set(previous.get(f.name, [])):
            continue
        keep = target.with_name(f"{target.stem}.before-{_version()}{target.suffix}")
        if not keep.exists():
            keep.write_bytes(current)
        shutil.copy2(f, target)
        updated.append(f.name)
    return updated


def clean_own_temp(temp: Path, max_age_s: float = 86400) -> int:
    """Remove this application's own temporary files older than a day (only inside <root>\\temp)."""
    removed, cutoff = 0, time.time() - max_age_s
    for item in sorted(temp.rglob("*"), key=lambda p: len(p.parts), reverse=True):
        try:
            if item.is_file() and item.stat().st_mtime < cutoff:
                item.unlink()
                removed += 1
            elif item.is_dir() and not any(item.iterdir()):
                item.rmdir()
        except OSError:
            continue
    return removed


def apply_environment(root: Path, settings: dict) -> None:
    """Point the backend at the storage root. Must run before `main` is imported."""
    p = layout(root)
    env = {
        "CINEFORGE_HOME": str(root),
        "CINEFORGE_DATA_DIR": str(p["data"]),
        "CINEFORGE_BACKUP_DIR": str(p["backups"]),
        "CINEFORGE_CONFIG_DIR": str(p["config"]),
        "CINEFORGE_DATABASE_URL": f"sqlite:///{p['db'].as_posix()}",
        "CINEFORGE_ALLOWED_HOSTS": "127.0.0.1,localhost",
        "CINEFORGE_CORS_ORIGINS": ",".join(TAURI_ORIGINS + ["http://localhost:5173", "http://localhost:5174"]),
        "CINEFORGE_MODE": str(settings.get("mode") or "auto"),
        "CINEFORGE_OFFLINE": "1" if settings.get("offline") else "0",
        "TMP": str(p["temp"]), "TEMP": str(p["temp"]),
    }
    if settings.get("models_dir"):
        env["CINEFORGE_MODELS_DIR"] = str(settings["models_dir"])
    os.environ.update(env)


# ---------------------------------------------------------------- single instance

class InstanceLock:
    """An OS-level lock on <root>\\runtime\\backend.lock; released automatically if the process dies."""

    def __init__(self, path: Path):
        self.path, self.handle = path, None

    def acquire(self) -> bool:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.handle = open(self.path, "a+b")
        try:
            if os.name == "nt":
                import msvcrt
                self.handle.seek(0)
                msvcrt.locking(self.handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except OSError:
            self.handle.close()
            self.handle = None
            return False

    def release(self) -> None:
        if self.handle is None:
            return
        try:
            if os.name == "nt":
                import msvcrt
                self.handle.seek(0)
                msvcrt.locking(self.handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.handle.fileno(), fcntl.LOCK_UN)
        finally:
            self.handle.close()
            self.handle = None


def held_by_another(root: Path) -> bool:
    lock = InstanceLock(layout(root)["runtime"] / "backend.lock")
    if lock.acquire():
        lock.release()
        return False
    return True


# ---------------------------------------------------------------- serving

def bind_loopback(preferred: int) -> socket.socket:
    """Bind 127.0.0.1 on the preferred port or the next free one in a fixed range. Never 0.0.0.0."""
    candidates = [preferred] + [p for p in range(DEFAULT_PORT, DEFAULT_PORT + PORT_RANGE) if p != preferred]
    for port in candidates:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            sock.bind(("127.0.0.1", port))
            sock.listen(128)
            sock.set_inheritable(False)
            return sock
        except OSError:
            sock.close()
    raise OSError(f"No free local port in {DEFAULT_PORT}-{DEFAULT_PORT + PORT_RANGE - 1}.")


def _parent_alive(pid: int) -> bool:
    if os.name == "nt":
        import ctypes
        handle = ctypes.windll.kernel32.OpenProcess(0x1000 | 0x00100000, False, pid)   # QUERY_LIMITED | SYNCHRONIZE
        if not handle:
            return False
        try:
            return ctypes.windll.kernel32.WaitForSingleObject(handle, 0) == 0x102            # WAIT_TIMEOUT: running
        finally:
            ctypes.windll.kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False



def detach_stdin():
    """Keep the shell's control pipe (stdin) for the watcher only and give the process the null device as stdin,
    so programs started later (FFmpeg, PowerShell, Piper) never inherit the pipe. On Windows, a child sharing the
    pipe blocks on it while the watcher's read is pending (synchronous I/O on one pipe is serialised), which hung
    FFmpeg's audio and film checks in the installed app. Returns a text stream over a private, non-inheritable
    copy of the pipe."""
    private = os.fdopen(os.dup(sys.stdin.fileno()), "r", encoding="utf-8", errors="replace")
    nul = os.open(os.devnull, os.O_RDONLY)
    os.dup2(nul, 0)
    os.close(nul)
    if os.name == "nt":   # subprocess reads the Win32 standard handle, not the C runtime's fd 0
        import ctypes
        import msvcrt
        ctypes.windll.kernel32.SetStdHandle(-10, msvcrt.get_osfhandle(0))   # STD_INPUT_HANDLE
    return private

def emit(tag: str, payload: dict) -> None:
    print(f"{tag} {json.dumps(payload)}", flush=True)


def serve(args) -> int:
    root, source = resolve_root(args.home)
    try:
        paths = prepare(root)
    except OSError as exc:
        emit(FAILED, {"code": "storage_unavailable", "message": f"Cannot use the storage folder {root}: {exc}"})
        return EXIT_FAILED
    lock = InstanceLock(paths["runtime"] / "backend.lock")
    if not lock.acquire():
        info = {}
        try:
            info = json.loads((paths["runtime"] / "runtime.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
        emit(FAILED, {"code": "already_running", "message": "Cinesaturn is already running for this storage folder.",
                      "port": info.get("port")})
        return EXIT_RUNNING
    settings = read_settings(root)
    clean_own_temp(paths["temp"])
    apply_environment(root, settings)
    os.environ["CINEFORGE_HOME_SOURCE"] = source   # lets the storage setup tell a new installation from an existing one
    try:
        sock = bind_loopback(args.port or int(settings.get("port") or DEFAULT_PORT))
    except OSError as exc:
        lock.release()
        emit(FAILED, {"code": "no_port", "message": str(exc)})
        return EXIT_PORTS
    port = sock.getsockname()[1]

    import asyncio

    try:
        import uvicorn

        import main as backend   # imported only now: configuration is read from the environment set above
    except Exception as exc:  # noqa: BLE001 - reported to the shell, never a silent crash
        lock.release()
        emit(FAILED, {"code": "import_failed", "message": f"{type(exc).__name__}: {exc}"[:500]})
        return EXIT_FAILED

    # keep-alive well above any client's polling interval: with the default 5 s a client polling every 5 s
    # reuses a connection the server is closing at that moment ("connection aborted")
    config = uvicorn.Config(backend.app, log_config=None, access_log=False, lifespan="on", timeout_graceful_shutdown=10,
                            timeout_keep_alive=60)
    server = uvicorn.Server(config)
    runtime_file = paths["runtime"] / "runtime.json"

    def announce():
        while not server.started and not server.should_exit:
            time.sleep(0.05)
        if server.started:
            info = {"port": port, "pid": os.getpid(), "url": f"http://127.0.0.1:{port}", "root": str(root),
                    "root_source": source, "started_at": datetime.now().isoformat(), "version": _version()}
            runtime_file.write_text(json.dumps(info, indent=2), encoding="utf-8")
            emit(READY, info)

    control = detach_stdin() if args.watch_stdin else None

    def watch_stdin():
        for line in control:                   # the shell writes "shutdown", or closes the pipe when it exits
            if line.strip().lower() in ("shutdown", "exit", "quit"):
                break
        server.should_exit = True

    def watch_parent(pid: int):
        while not server.should_exit:
            if not _parent_alive(pid):
                server.should_exit = True
            time.sleep(1.0)

    threading.Thread(target=announce, daemon=True).start()
    if args.watch_stdin:
        threading.Thread(target=watch_stdin, daemon=True).start()
    if args.parent_pid:
        threading.Thread(target=watch_parent, args=(args.parent_pid,), daemon=True).start()
    code = 0
    try:
        asyncio.run(server.serve(sockets=[sock]))
        if not server.started:   # lifespan start-up failed (e.g. an upgrade was refused and rolled back)
            emit(FAILED, {"code": "startup_failed",
                          "message": "The backend could not start. See the log in the data folder (data\\logs)."})
            code = EXIT_FAILED
    finally:
        sock.close()
        try:
            runtime_file.unlink()
        except OSError:
            pass
        lock.release()
    return code


def _version() -> str:
    try:
        from app.core.version import APP_VERSION
        return APP_VERSION
    except Exception:  # noqa: BLE001
        return "unknown"


# ---------------------------------------------------------------- administration

def cmd_paths(args) -> int:
    root, source = resolve_root(args.home)
    p = layout(root)
    print(json.dumps({"root": str(root), "source": source, "pointer_file": str(pointer_file()),
                      **{k: str(v) for k, v in p.items()}, "settings": read_settings(root),
                      "running": held_by_another(root) if root.exists() else False}, indent=2))
    return 0


def cmd_check(args) -> int:
    root, source = resolve_root(args.home)
    prepare(root)
    apply_environment(root, read_settings(root))
    from app.production import environment
    from app.editing import ffmpeg
    print(json.dumps({"root": str(root), "source": source, "version": _version(), "mode": environment.operating_mode(),
                      "paths": environment.storage_paths(), "network": environment.network_policy(),
                      "ffmpeg": {k: ffmpeg.discover().get(k) for k in ("available", "path", "version")}},
                     indent=2, default=str))
    return 0


def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def cmd_relocate(args) -> int:
    """Copy every data file to a new root, verify each by SHA-256, then switch. The old folder is kept."""
    root, _ = resolve_root(args.home)
    target = Path(args.to).expanduser().resolve()
    if held_by_another(root):
        print("REFUSED: Cinesaturn is running. Close the application first.")
        return EXIT_RUNNING
    if target == root or root in target.parents:
        print("REFUSED: the new folder must not be the current folder or inside it.")
        return EXIT_FAILED
    if target.exists() and any(target.iterdir()):
        print(f"REFUSED: {target} is not empty. Choose an empty or new folder.")
        return EXIT_FAILED
    files = [f for f in root.rglob("*") if f.is_file() and f.relative_to(root).parts[0] not in LAYOUT_SKIP]
    need = sum(f.stat().st_size for f in files)
    target.mkdir(parents=True, exist_ok=True)
    free = shutil.disk_usage(target).free
    if free < need * 1.1 + 500 * 1024**2:
        print(f"REFUSED: {free // 2**20} MB free at {target}, {need // 2**20} MB needed. Nothing changed.")
        return EXIT_FAILED
    print(f"Copying {len(files)} files ({need // 2**20} MB) to {target} ...")
    bad = []
    for f in files:
        dest = target / f.relative_to(root)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, dest)
        if _sha(f) != _sha(dest):
            bad.append(str(f.relative_to(root)))
    if bad:
        print(f"REFUSED: {len(bad)} file(s) did not copy exactly, e.g. {bad[:3]}. The application still uses {root}; "
              f"the partial copy in {target} was left for inspection.")
        return EXIT_FAILED
    prepare(target)
    pointer = pointer_file()
    pointer.parent.mkdir(parents=True, exist_ok=True)
    pointer.write_text(json.dumps({"root": str(target), "previous_root": str(root),
                                   "relocated_at": datetime.now().isoformat()}, indent=2), encoding="utf-8")
    print(f"Done: {len(files)} files verified. Cinesaturn now uses {target}. The previous folder {root} was NOT deleted; "
          "remove it yourself once you have checked your projects.")
    if os.environ.get("CINEFORGE_HOME") or (program_dir() / "portable.flag").exists():
        print("Note: CINEFORGE_HOME or portable mode overrides the saved location; update it to use the new folder.")
    return 0


def cmd_rollback_location(args) -> int:
    """Undo a relocate: point Cinesaturn back at the previous folder recorded by relocate. Copies and deletes nothing."""
    root, _ = resolve_root(args.home)
    pointer = pointer_file()
    try:
        saved = json.loads(pointer.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        print("Nothing to roll back: no location was saved by relocate.")
        return EXIT_FAILED
    previous = saved.get("previous_root")
    if not previous or not (Path(previous) / "database").exists():
        print(f"REFUSED: the previous folder {previous!r} is not available. Nothing changed.")
        return EXIT_FAILED
    if held_by_another(root):
        print("REFUSED: Cinesaturn is running. Close the application first.")
        return EXIT_RUNNING
    pointer.write_text(json.dumps({"root": previous, "previous_root": saved.get("root"),
                                   "rolled_back_at": datetime.now().isoformat()}, indent=2), encoding="utf-8")
    print(f"Done: Cinesaturn uses {previous} again. {saved.get('root')} was not deleted.")
    return 0


def cmd_restore(args) -> int:
    root, _ = resolve_root(args.home)
    prepare(root)
    if args.apply and held_by_another(root):
        print("REFUSED: Cinesaturn is running. Close the application first.")
        return EXIT_RUNNING
    apply_environment(root, read_settings(root))
    from app.tools import restore_backup
    return restore_backup.main([args.backup, *(["--apply"] if args.apply else []), "--port", "1"])


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="cineforge-backend", description="Cinesaturn local service")
    ap.add_argument("--home", help="storage root (overrides every other setting)")
    sub = ap.add_subparsers(dest="command")
    s = sub.add_parser("serve")
    s.add_argument("--port", type=int, default=0, help=f"preferred port (default {DEFAULT_PORT}, from settings)")
    s.add_argument("--watch-stdin", action="store_true", help="stop when stdin says 'shutdown' or is closed")
    s.add_argument("--parent-pid", type=int, default=0, help="stop when this process exits")
    sub.add_parser("paths")
    sub.add_parser("check")
    sub.add_parser("version")
    r = sub.add_parser("relocate")
    r.add_argument("--to", required=True)
    sub.add_parser("rollback-location")
    b = sub.add_parser("restore")
    b.add_argument("backup")
    b.add_argument("--apply", action="store_true")
    return ap


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    command = args.command or "serve"
    if command == "serve" and not hasattr(args, "port"):
        args = build_parser().parse_args([*(argv or sys.argv[1:]), "serve"])
    if command == "version":
        print(_version())
        return 0
    return {"serve": serve, "paths": cmd_paths, "check": cmd_check, "relocate": cmd_relocate,
            "rollback-location": cmd_rollback_location, "restore": cmd_restore}[command](args)


if __name__ == "__main__":
    sys.exit(main())
