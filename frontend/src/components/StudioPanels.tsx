import { useEffect, useState } from "react";
import { Activity, DatabaseBackup, LoaderCircle, RefreshCw, ShieldCheck, Trash2 } from "lucide-react";

import { api } from "../api/client";
import type { BackupInfo, CleanupKind, CleanupReport, Diagnostics, StudioStorage } from "../types";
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

const KIND_LABEL: Record<CleanupKind, string> = {
  superseded_render: "Superseded final renders (never approved)",
  comfyui_duplicate: "ComfyUI output copies already in the asset library",
  render_work: "Leftover render work folders",
};

/** Phase 8 (H-05): storage clean-up. Moves files to a recycle folder with a manifest; nothing is deleted. */
export function CleanupPanel() {
  const [report, setReport] = useState<CleanupReport | null>(null);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [confirm, setConfirm] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  async function load() {
    setBusy(true);
    try {
      setReport(await api.cleanupReport());
      setSelected(new Set());
      setConfirm("");
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "Could not scan storage.");
    } finally {
      setBusy(false);
    }
  }

  function toggle(id: string) {
    setSelected((cur) => { const next = new Set(cur); if (next.has(id)) next.delete(id); else next.add(id); return next; });
  }

  async function move() {
    setBusy(true);
    try {
      const r = await api.cleanupMove([...selected], confirm);
      setMessage(`Moved ${r.moved} item(s), ${bytes(r.bytes)}, to recycle batch ${r.batch}. Manifest: ${r.manifest}`);
      setReport(await api.cleanupReport());
      setSelected(new Set());
      setConfirm("");
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "Clean-up failed.");
    } finally {
      setBusy(false);
    }
  }

  const chosenBytes = report?.candidates.filter((c) => selected.has(c.id)).reduce((n, c) => n + c.bytes, 0) ?? 0;
  return (
    <div className="cf-au-panel" data-testid="cleanup-panel">
      <h2><Trash2 size={16} /> Storage clean-up</h2>
      <p className="cf-muted">Finds files that are safe to set aside. Selected items are <strong>moved</strong> to a recycle folder with a manifest of their original paths — nothing is deleted, and approved work is never listed.</p>
      <div className="cf-dir-controls">
        <button className="cf-stage-btn" disabled={busy} onClick={load}>{busy ? <LoaderCircle className="cf-spinner" size={13} /> : <RefreshCw size={13} />} {report ? "Scan again" : "Scan storage"}</button>
      </div>
      {report && (report.candidates.length === 0 ? <p className="cf-muted">Nothing to clean up.</p> : (
        <>
          <small>{report.candidates.length} item(s), {bytes(report.total_bytes)} in total.</small>
          {(Object.keys(KIND_LABEL) as CleanupKind[]).filter((k) => report.by_kind[k]).map((k) => (
            <div key={k}>
              <strong>{KIND_LABEL[k]}</strong> · {report.by_kind[k]!.count} · {bytes(report.by_kind[k]!.bytes)}
              <ul className="cf-ed-issues">
                {report.candidates.filter((c) => c.kind === k).map((c) => (
                  <li key={c.id}>
                    <label>
                      <input type="checkbox" aria-label={`Select ${c.path}`} checked={selected.has(c.id)} onChange={() => toggle(c.id)} />{" "}
                      <code>{c.path}</code> · {bytes(c.bytes)} · {c.reason}
                    </label>
                  </li>
                ))}
              </ul>
            </div>
          ))}
          <div className="cf-dir-controls">
            <input className="cf-ed-note" placeholder="Type MOVE to confirm" value={confirm} onChange={(e) => setConfirm(e.target.value)} aria-label="Confirmation" />
            <button className="cf-stage-btn primary" disabled={busy || selected.size === 0 || confirm !== "MOVE"} onClick={move}>
              <Trash2 size={13} /> Move {selected.size} item(s) ({bytes(chosenBytes)}) to recycle
            </button>
          </div>
          <small className="cf-muted">Recycle folder: <code>{report.recycle_dir}</code></small>
        </>
      ))}
      {report && report.recycle_batches.length > 0 && (
        <small className="cf-muted">Recycle batches: {report.recycle_batches.map((b) => `${b.name} (${b.items ?? "?"} items)`).join(", ")}. To restore, move items back using the paths in each manifest.json.</small>
      )}
      {message && <small>{message}</small>}
    </div>
  );
}

/** Phase 8 (H-10): one read-only view of engines, GPU, disk and recent failures. */
export function DiagnosticsPanel() {
  const [d, setD] = useState<Diagnostics | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function load() {
    setBusy(true);
    try {
      setD(await api.diagnostics());
      setError("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Diagnostics unavailable.");
    } finally {
      setBusy(false);
    }
  }
  useEffect(() => {
    let cancelled = false;
    api.diagnostics()
      .then((v) => { if (!cancelled) setD(v); })
      .catch((err) => { if (!cancelled) setError(err instanceof Error ? err.message : "Diagnostics unavailable."); });
    return () => { cancelled = true; };
  }, []);

  return (
    <div className="cf-au-panel" data-testid="diagnostics-panel">
      <h2><Activity size={16} /> Diagnostics</h2>
      <div className="cf-dir-controls">
        <button className="cf-stage-btn" disabled={busy} onClick={load}>{busy ? <LoaderCircle className="cf-spinner" size={13} /> : <RefreshCw size={13} />} Check again</button>
        {d && <span className={d.status === "ok" ? "cf-muted" : "cf-stage-error"}>{d.status === "ok" ? "All systems normal" : "Needs attention"} · v{d.version}</span>}
      </div>
      {error && <small className="cf-stage-error">{error}</small>}
      {d && (
        <>
          {d.problems.length > 0 && <ul className="cf-ed-issues">{d.problems.map((p) => <li key={p}>{p}</li>)}</ul>}
          <ul className="cf-ed-issues">
            {d.engines.map((e) => <li key={e.name}>{e.name} ({e.kind}{e.required === false ? ", optional" : ""}) · {e.status}{e.version ? ` · ${e.version}` : ""}</li>)}
            <li>GPU: {d.gpu.name ?? "not detected"} · coordinator {d.gpu.state}{d.gpu.total_mib ? ` · ${d.gpu.used_mib} / ${d.gpu.total_mib} MiB` : ""}</li>
            <li>Disk: {d.disk.free_gb} GB free of {d.disk.total_gb} GB · studio data {d.disk.studio_gb} GB</li>
            <li>Last 24 h: {d.recent.failed_ai_jobs_24h} failed AI job(s), {d.recent.failed_renders_24h} failed render(s) · {d.recent.log_errors} error line(s) in the log</li>
          </ul>
          <small className="cf-muted">Log file: <code>{d.recent.log_file}</code></small>
        </>
      )}
    </div>
  );
}
