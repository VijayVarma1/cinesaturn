"""
Restore a CineForge studio backup (offline). Usage, with the backend STOPPED:

    conda activate cineforge
    cd backend
    python -m app.tools.restore_backup <backup.zip>            # verify + extract to a staging folder only
    python -m app.tools.restore_backup <backup.zip> --apply    # also swap it in (current state kept as a safety copy)

Nothing is deleted: the current database and data folder are renamed with a timestamp before the swap.
"""

import argparse
import hashlib
import json
import shutil
import socket
import sys
import zipfile
from datetime import datetime
from pathlib import Path

from app.core.config import BACKUP_DIR, DATA_DIR, DATABASE_URL


def backend_running(port: int = 8000) -> bool:
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("backup")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--port", type=int, default=8000)
    args = ap.parse_args(argv)
    src = Path(args.backup).resolve()
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    staging = BACKUP_DIR / f"restore_staging_{stamp}"  # same drive as backups; tests redirect it
    with zipfile.ZipFile(src) as z:
        manifest = json.loads(z.read("manifest.json"))
        print(f"Backup {src.name}: app {manifest['app_version']}, schema {manifest['schema_revision']}, "
              f"{len(manifest['files'])} files, created {manifest['created_at']}")
        z.extractall(staging)
    bad = [f["path"] for f in manifest["files"]
           if hashlib.sha256((staging / f["path"]).read_bytes()).hexdigest() != f["sha256"]]
    if bad:
        shutil.rmtree(staging, ignore_errors=True)
        print(f"REFUSED: {len(bad)} file(s) fail their SHA-256 check, e.g. {bad[:3]}. Nothing changed.")
        return 2
    print("Verified: every file matches its SHA-256.")
    if not args.apply:
        shutil.rmtree(staging, ignore_errors=True)
        print("Dry run: nothing changed. Re-run with --apply (backend stopped) to restore.")
        return 0
    if backend_running(args.port):
        shutil.rmtree(staging, ignore_errors=True)
        print("REFUSED: the backend is running on port %d. Stop it first." % args.port)
        return 3
    db_path = Path(DATABASE_URL.removeprefix("sqlite:///"))
    if db_path.exists():
        db_path.rename(db_path.with_name(f"{db_path.stem}_before_restore_{stamp}.db"))
    if DATA_DIR.exists():
        DATA_DIR.rename(DATA_DIR.with_name(f"{DATA_DIR.name}_before_restore_{stamp}"))
    shutil.move(str(staging / "cineforge.db"), db_path)
    shutil.move(str(staging / "data"), DATA_DIR) if (staging / "data").exists() else DATA_DIR.mkdir(parents=True)
    if (staging / "voice_data").exists():  # Voice Studio folder kept outside the data folder (0.20.0)
        from app.voice.storage import data_dir as voice_data_dir
        vdir = voice_data_dir()
        if vdir.exists():
            vdir.rename(vdir.with_name(f"{vdir.name}_before_restore_{stamp}"))
        vdir.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(staging / "voice_data"), vdir)
    shutil.rmtree(staging, ignore_errors=True)
    print(f"Restored. Previous state kept as *_before_restore_{stamp}. Start the backend; migrations run as usual.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
