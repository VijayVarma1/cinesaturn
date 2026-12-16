"""CI: Alembic migrations form one chain, apply cleanly to an empty database and leave it at the single head."""
import os
import sys
import tempfile
from pathlib import Path

tmp = Path(tempfile.mkdtemp(prefix="cinesaturn_migrations_"))
os.environ["CINEFORGE_DATABASE_URL"] = f"sqlite:///{(tmp / 'check.db').as_posix()}"
os.environ["CINEFORGE_DATA_DIR"] = str(tmp / "data")
os.environ["CINEFORGE_BACKUP_DIR"] = str(tmp / "backups")
os.environ["CINEFORGE_CONFIG_DIR"] = str(tmp / "config")
os.environ["CINEFORGE_COMFYUI_AUTOSTART"] = "0"
BACKEND = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(BACKEND))
os.chdir(BACKEND)

from alembic.script import ScriptDirectory  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402

from app.core import migrations  # noqa: E402

engine = create_engine(os.environ["CINEFORGE_DATABASE_URL"])
script = ScriptDirectory.from_config(migrations._alembic_config(engine))
heads = script.get_heads()
if len(heads) != 1:
    sys.exit(f"expected one migration head, found {heads}")
migrations.run_migrations(engine, tmp / "backups")
with engine.connect() as c:
    current = c.execute(text("select version_num from alembic_version")).scalar()
if current != heads[0]:
    sys.exit(f"database at {current}, head is {heads[0]}")
revisions = list(script.walk_revisions())
print(f"migrations ok: {len(revisions)} revisions, head {heads[0]}")
