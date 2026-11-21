import { useEffect, useState } from "react";
import { DatabaseBackup, LoaderCircle, ShieldCheck } from "lucide-react";

import { api } from "../api/client";
import type { BackupInfo, StudioStorage } from "../types";
import { bytes } from "../utils/format";

/** Sidebar card: real disk usage of the studio data folder and free space on its drive. */
export function StorageCard() {
  const [s, setS] = useState<StudioStorage | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let cancelled = false;
    const load = () => api.storage().then((v) => { if (!cancelled) { setS(v); setFailed(false); } }).catch(() => { if (!cancelled) setFailed(true); });
    load();
    const id = window.setInterval(load, 60000);
    return () => { cancelled = true; window.clearInterval(id); };
  }, []);
  return (
    <div className="storage-card" title={s ? `${s.data_dir}\nBackups: ${s.backup_dir}` : undefined}>
      <div className="storage-title">
        <span>Studio storage</span>
        <span>{s ? `${s.drive_used_percent}%` : "—"}</span>
      </div>
      <div className="storage-bar"><div style={{ width: `${s?.drive_used_percent ?? 0}%` }} /></div>
      <small className={s?.low_space ? "cf-stage-error" : undefined}>
        {failed ? "Storage unavailable (backend offline)" : s ? `Media ${bytes(s.data_bytes)} · ${bytes(s.drive_free)} free on drive` : "Reading storage…"}
      </small>
    </div>
  );
}

/** Settings panel: studio-wide backups (database snapshot + all media), verification, restore instructions. */
export function BackupsPanel() {
  const [list, setList] = useState<BackupInfo[] | null>(null);
  const [note, setNote] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let cancelled = false;
    api.backups().then((b) => { if (!cancelled) setList(b); }).catch(() => { if (!cancelled) setList([]); });
    return () => { cancelled = true; };
  }, []);

  async function create() {
    setBusy(true);
    setMessage("Creating backup… (database snapshot + every media file)");
    try {
      await api.createBackup(note);
      for (let i = 0; i < 120; i++) {
        await new Promise((r) => setTimeout(r, 2000));
        const b = await api.backups();
        if (b.length > (list?.length ?? 0)) { setList(b); setMessage(`Backup created: ${b[0].name}`); setNote(""); return; }
      }
      setMessage("The backup is taking long; refresh this page later.");
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "Backup failed.");
    } finally {
      setBusy(false);
    }
  }

  async function verify(name: string) {
    setBusy(true);
    try {
      const v = await api.verifyBackup(name);
      setMessage(v.ok ? `${name}: verified — ${v.files_checked} files match, database integrity ok, ${v.projects} project(s).`
        : `${name}: PROBLEMS — ${v.hash_mismatches.length} file(s) differ, database integrity: ${v.database_integrity}.`);
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "Verification failed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="cf-au-panel">
      <h2><DatabaseBackup size={16} /> Backups</h2>
      <p className="cf-muted">A studio backup is a consistent snapshot of the database plus every media file, with SHA-256 for each file. It stays on this computer.</p>
      <div className="cf-dir-controls">
        <input className="cf-ed-note" placeholder="Note (optional)" value={note} maxLength={500} onChange={(e) => setNote(e.target.value)} />
        <button className="cf-stage-btn primary" disabled={busy} onClick={create}>{busy ? <LoaderCircle className="cf-spinner" size={13} /> : <DatabaseBackup size={13} />} Back up now</button>
      </div>
      {message && <small>{message}</small>}
      {list === null ? <LoaderCircle className="cf-spinner" size={18} /> : list.length === 0 ? <p className="cf-muted">No studio backups yet.</p> : (
        <ul className="cf-ed-issues">
          {list.map((b) => (
            <li key={b.name}>
              {b.name} · {bytes(b.bytes)} · {b.created_at ? new Date(b.created_at).toLocaleString() : ""} · schema {b.schema_revision}{b.note ? ` · ${b.note}` : ""}
              {b.error ? <span className="cf-stage-error"> · {b.error}</span> : (
                <button className="cf-stage-btn" disabled={busy} onClick={() => verify(b.name)}><ShieldCheck size={12} /> Verify</button>
              )}
            </li>
          ))}
        </ul>
      )}
      <small className="cf-muted">Restore (backend stopped): <code>python -m app.tools.restore_backup &lt;backup.zip&gt; --apply</code> — the current state is kept as a safety copy.</small>
    </div>
  );
}
