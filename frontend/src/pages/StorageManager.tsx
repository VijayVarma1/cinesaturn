import { useCallback, useEffect, useMemo, useState } from "react";
import { ChevronRight, HardDrive, LoaderCircle, Lock, RefreshCw, RotateCcw, Trash2 } from "lucide-react";

import {
  api, type DeleteRef, type StorageReport, type TempList, type TrashList, type UnusedList, type WorkspaceTarget,
} from "../api/client";
import { DeleteDialog } from "../components/DeleteDialog";
import CategoryInventory from "../components/StorageInventory";
import { bytes } from "../utils/format";

type Tab = "overview" | "category" | "trash" | "unused" | "temporary";
const fmtDate = (iso: string | null) => (iso ? new Date(iso).toLocaleString() : "—");

function useSelection<T extends string | number>() {
  const [sel, setSel] = useState<Set<T>>(new Set());
  const toggle = (id: T) => setSel((s) => { const n = new Set(s); if (n.has(id)) n.delete(id); else n.add(id); return n; });
  return { sel, toggle, set: (ids: T[]) => setSel(new Set(ids)), clear: () => setSel(new Set()) };
}

function Overview({ report, onRefresh, loading, measuringModels = false, onOpen }: {
  report: StorageReport | null; onRefresh: () => void; loading: boolean; measuringModels?: boolean;
  onOpen?: (key: string) => void;
}) {
  if (!report) return <p className="cf-muted"><LoaderCircle className="cf-spinner" size={16} /> Measuring storage…</p>;
  const d = report.drive;
  const pct = d.total ? (100 * d.used) / d.total : 0;
  return (
    <div className="cf-sm-overview">
      <div className="cf-sm-drive">
        <div className="cf-sm-drive-head">
          <strong>Drive</strong><span>{bytes(d.used)} used of {bytes(d.total)} · {bytes(d.free)} free</span>
          <button className="text-button" onClick={onRefresh} disabled={loading}>
            {loading ? <LoaderCircle className="cf-spinner" size={14} /> : <RefreshCw size={14} />} Refresh</button>
        </div>
        <div className="cf-progress-track" role="meter" aria-label="Drive used" aria-valuemin={0} aria-valuemax={100}
          aria-valuenow={Math.round(pct)}><div className="cf-progress-fill" style={{ width: `${pct}%` }} /></div>
        <p className="cf-muted">Cinesaturn uses <strong>{bytes(report.managed_bytes)}</strong> (studio data and backups).
          Data folder: <code>{report.data_dir}</code> · Backups: <code>{report.backup_dir}</code></p>
      </div>
      <h3>Your studio data</h3>
      <table className="cf-sm-table" data-testid="storage-categories">
        <thead><tr><th>Category</th><th>Files / items</th><th>On disk</th><th>Notes</th><th /></tr></thead>
        <tbody>{report.categories.map((c) => (
          <tr key={c.key} className="cf-sm-cat-row" role="button" tabIndex={0} aria-label={`Open ${c.label}`}
            data-testid={`category-${c.key}`} onClick={() => onOpen?.(c.key)}
            onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onOpen?.(c.key); } }}>
            <td><strong>{c.label}</strong></td><td>{c.count} {c.unit === "items" ? "item(s)" : "file(s)"}</td>
            <td>{bytes(c.bytes)}</td>
            <td><small>{c.note}</small><br /><small className="cf-muted"><code>{c.path}</code></small></td>
            <td className="cf-sm-open"><span>View files</span> <ChevronRight size={15} /></td></tr>))}</tbody>
      </table>
      <h3>Models and runtimes</h3>
      <p className="cf-muted">Installed software and AI models, shown separately from your media. They are not deleted
        here; manage them in Settings.</p>
      <table className="cf-sm-table" data-testid="storage-models">
        <thead><tr><th>Component</th><th>Files</th><th>On disk</th><th>Location</th></tr></thead>
        <tbody>{report.models.length ? report.models.map((m) => (
          <tr key={m.key}><td>{m.label}</td><td>{m.count}</td><td>{bytes(m.bytes)}</td>
            <td><small><code>{m.paths.join(" · ")}</code></small></td></tr>))
          : <tr><td colSpan={4}><small className="cf-muted">{measuringModels
            ? "Measuring models and runtimes (large folders can take a while)…"
            : "No models or runtimes found."}</small></td></tr>}</tbody>
      </table>
    </div>
  );
}

function TrashView({ onChanged }: { onChanged: () => void }) {
  const [list, setList] = useState<TrashList | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [confirm, setConfirm] = useState<"purge" | "empty" | null>(null);
  const [typed, setTyped] = useState("");
  const [backupsOk, setBackupsOk] = useState(false);
  const s = useSelection<number>();
  const load = useCallback(() => api.listTrash().then(setList).catch((e) => setMsg(String(e.message ?? e))), []);
  useEffect(() => { void load(); }, [load]);
  const selected = list?.items.filter((i) => s.sel.has(i.id)) ?? [];
  const selBytes = selected.reduce((n, i) => n + i.bytes, 0);
  const backups = (confirm === "empty" ? list?.items ?? [] : selected).filter((i) => i.kind === "backup").length;
  const run = async (fn: () => Promise<string>) => {
    setBusy(true);
    try { setMsg(await fn()); s.clear(); await load(); onChanged(); }
    catch (e) { setMsg(e instanceof Error ? e.message : String(e)); }
    finally { setBusy(false); setConfirm(null); setTyped(""); setBackupsOk(false); }
  };
  if (!list) return <p className="cf-muted"><LoaderCircle className="cf-spinner" size={16} /> Loading Trash…</p>;
  return (
    <div className="cf-sm-trash">
      <div className="cf-sm-toolbar">
        <span><strong>{list.count}</strong> item(s) in Trash · <strong>{bytes(list.bytes)}</strong></span>
        <button className="text-button" onClick={() => s.set(list.items.map((i) => i.id))} disabled={!list.count}>Select all</button>
        <button className="text-button" onClick={s.clear} disabled={!s.sel.size}>Deselect all</button>
        <span className="cf-sm-sel">{s.sel.size} selected · {bytes(selBytes)}</span>
        <button className="cf-stage-btn" disabled={busy || !s.sel.size} onClick={() => run(async () => {
          const r = await api.restoreTrash([...s.sel]);
          const failed = r.results.filter((x) => !x.ok);
          return `Restored ${r.restored} item(s).` + (failed.length ? ` Not restored: ${failed.map((f) => f.reason).join(" ")}` : "");
        })}><RotateCcw size={12} /> Restore selected</button>
        <button className="cf-stage-btn danger" disabled={busy || !s.sel.size} onClick={() => setConfirm("purge")}>
          <Trash2 size={12} /> Delete permanently</button>
        <button className="cf-stage-btn danger" disabled={busy || !list.count} onClick={() => setConfirm("empty")}>Empty Trash</button>
      </div>
      {confirm && (
        <div className="cf-sm-confirm" role="alertdialog" aria-label="Confirm permanent deletion">
          <p><strong>This cannot be undone.</strong> {confirm === "empty"
            ? `All ${list.count} item(s) (${bytes(list.bytes)}) will be removed from disk.`
            : `${s.sel.size} item(s) (${bytes(selBytes)}) will be removed from disk.`} Their files are deleted; a short
            record of what was deleted is kept.</p>
          {confirm === "empty" && <label>Type EMPTY to confirm <input value={typed} onChange={(e) => setTyped(e.target.value)}
            aria-label="Type EMPTY to confirm" /></label>}
          {backups > 0 && <label className="cf-sm-backup-confirm"><input type="checkbox" checked={backupsOk}
            onChange={(e) => setBackupsOk(e.target.checked)} aria-label="Confirm deleting backups" /> This includes
            <strong> {backups} backup(s)</strong>. I understand they will be deleted for good and cannot be used to
            restore the studio.</label>}
          <div className="cf-form-actions">
            <button className="cf-cancel-button" onClick={() => { setConfirm(null); setTyped(""); }}>Cancel</button>
            <button className="danger-button"
              disabled={busy || (confirm === "empty" && typed !== "EMPTY") || (backups > 0 && !backupsOk)}
              onClick={() => run(async () => {
                const r = confirm === "empty" ? await api.emptyTrash(typed, backupsOk)
                  : await api.purgeTrash([...s.sel], backupsOk);
                const failed = r.results.filter((x) => !x.ok);
                return `Permanently deleted ${r.purged} item(s); ${bytes(r.freed_bytes)} freed.`
                  + (failed.length ? ` ${failed.length} could not be removed: ${failed.map((f) => f.reason).join(" ")}` : "");
              })}>Delete permanently</button>
          </div>
        </div>
      )}
      {msg && <p className="cf-sm-msg" role="status">{msg}</p>}
      {list.items.length === 0 ? <p className="cf-muted">Trash is empty.</p> : (
        <table className="cf-sm-table" data-testid="trash-table">
          <thead><tr><th /><th>Name</th><th>Type</th><th>From</th><th>Deleted</th><th>Size</th><th /></tr></thead>
          <tbody>{list.items.map((i) => (
            <tr key={i.id}>
              <td><input type="checkbox" checked={s.sel.has(i.id)} onChange={() => s.toggle(i.id)} aria-label={`Select ${i.label}`} /></td>
              <td>{i.label}{i.note && <><br /><small className="cf-muted">{i.note}</small></>}</td><td>{i.type}</td>
              <td>{i.project || "—"}<br /><small className="cf-muted">{i.location}</small></td>
              <td>{fmtDate(i.deleted_at)}</td><td>{bytes(i.bytes)}</td>
              <td><button className="cf-stage-btn" disabled={busy} aria-label={`Restore ${i.label}`}
                onClick={() => run(async () => {
                  const r = await api.restoreTrash([i.id]);
                  return r.restored ? `Restored ${i.label}.` : `Not restored: ${r.results[0]?.reason ?? ""}`;
                })}><RotateCcw size={12} /> Restore</button></td>
            </tr>))}</tbody>
        </table>
      )}
      <p className="cf-muted"><small>Trash folder: <code>{list.location}</code></small></p>
    </div>
  );
}

function UnusedView({ onChanged }: { onChanged: () => void }) {
  const [list, setList] = useState<UnusedList | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [del, setDel] = useState<DeleteRef[] | null>(null);
  const s = useSelection<number>();
  const load = useCallback(() => api.unusedAssets().then(setList).catch((e) => setError(String(e.message ?? e))), []);
  useEffect(() => { void load(); }, [load]);
  const selectable = list?.items.filter((i) => i.kind === "asset" && i.id !== null) ?? [];
  const selBytes = selectable.filter((i) => s.sel.has(i.id!)).reduce((n, i) => n + i.bytes, 0);
  if (error) return <p className="cf-alert" role="alert">{error}</p>;
  if (!list) return <p className="cf-muted"><LoaderCircle className="cf-spinner" size={16} /> Checking every reference…</p>;
  return (
    <div className="cf-sm-unused">
      <p className="cf-muted">Assets that are not approved and not used by any timeline, audio mix, identity, render or
        storyboard, in active and archived projects. Nothing is deleted automatically.
        <strong> {list.safe_count}</strong> safe to remove ({bytes(list.safe_bytes)}); <strong>{list.uncertain_count}</strong> uncertain
        (review first — not recommended for deletion).</p>
      <div className="cf-sm-toolbar">
        <button className="text-button" onClick={() => s.set(selectable.filter((i) => i.safe).map((i) => i.id!))}>Select all safe</button>
        <button className="text-button" onClick={s.clear} disabled={!s.sel.size}>Deselect all</button>
        <span className="cf-sm-sel">{s.sel.size} selected · {bytes(selBytes)}</span>
        <button className="cf-stage-btn" disabled={!s.sel.size}
          onClick={() => setDel([...s.sel].map((id) => ({ kind: "asset", id })))}><Trash2 size={12} /> Move selected to Trash</button>
      </div>
      <table className="cf-sm-table" data-testid="unused-table">
        <thead><tr><th /><th>File</th><th>Type</th><th>Project</th><th>Size</th><th>Modified</th><th>Why</th></tr></thead>
        <tbody>{list.items.map((i, n) => (
          <tr key={`${i.kind}-${i.id ?? n}`} className={i.safe ? "safe" : "uncertain"}>
            <td>{i.kind === "asset" && i.id !== null ? <input type="checkbox" checked={s.sel.has(i.id)}
              onChange={() => s.toggle(i.id!)} aria-label={`Select ${i.name}`} /> : null}</td>
            <td>{i.name}<br /><small className="cf-muted"><code>{i.path}</code></small></td><td>{i.type}</td>
            <td>{i.project || "—"}</td><td>{bytes(i.bytes)}</td><td>{i.modified ? fmtDate(i.modified) : "missing"}</td>
            <td><span className={`cf-brief-pill ${i.safe ? "approved" : "pending"}`}>{i.safe ? "Safe" : "Uncertain"}</span>
              <br /><small>{i.reason}</small></td>
          </tr>))}</tbody>
      </table>
      {del && <DeleteDialog items={del} title="Move unused assets to Trash" onClose={() => setDel(null)}
        onDeleted={() => { s.clear(); void load(); onChanged(); }} />}
    </div>
  );
}

function TemporaryView({ onChanged }: { onChanged: () => void }) {
  const [list, setList] = useState<TempList | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [confirming, setConfirming] = useState(false);
  const s = useSelection<string>();
  const load = useCallback(() => api.temporaryFiles().then(setList).catch((e) => setMsg(String(e.message ?? e))), []);
  useEffect(() => { void load(); }, [load]);
  const selBytes = list?.items.filter((i) => s.sel.has(i.id)).reduce((n, i) => n + i.bytes, 0) ?? 0;
  const free = list?.items.filter((i) => !i.in_use) ?? [];
  if (!list) return <p className="cf-muted"><LoaderCircle className="cf-spinner" size={16} /> Looking for temporary files…</p>;
  return (
    <div className="cf-sm-temp">
      <p className="cf-muted">Only disposable files: leftover render working folders, Cinesaturn temporary files, Voice
        Studio temporary files and incomplete downloads. Files a running job could be using, or that changed in the
        last hour, are shown as in use and cannot be removed. Models, ComfyUI working data and your originals are never
        listed. Removal is permanent.</p>
      <div className="cf-sm-toolbar">
        <span><strong>{list.items.length}</strong> file(s) · {bytes(list.bytes)} · {list.items.length - free.length} in use</span>
        <button className="text-button" onClick={() => s.set(free.map((i) => i.id))} disabled={!free.length}>Select all</button>
        <button className="text-button" onClick={s.clear} disabled={!s.sel.size}>Deselect all</button>
        <span className="cf-sm-sel">{s.sel.size} selected · {bytes(selBytes)}</span>
        <button className="cf-stage-btn danger" disabled={!s.sel.size} onClick={() => setConfirming(true)}>Remove selected</button>
      </div>
      {confirming && (
        <div className="cf-sm-confirm" role="alertdialog" aria-label="Confirm clean-up">
          <p>Remove {s.sel.size} temporary item(s), freeing about {bytes(selBytes)}? This cannot be undone.</p>
          <div className="cf-form-actions">
            <button className="cf-cancel-button" onClick={() => setConfirming(false)}>Cancel</button>
            <button className="danger-button" onClick={async () => {
              try {
                const r = await api.cleanTemporary([...s.sel]);
                setMsg(`Removed ${r.removed} item(s); ${bytes(r.freed_bytes)} freed.` +
                  (r.skipped.length ? ` Skipped ${r.skipped.length}: ${r.skipped.map((x) => x.reason).join(" ")}` : ""));
              } catch (e) { setMsg(e instanceof Error ? e.message : String(e)); }
              setConfirming(false); s.clear(); await load(); onChanged();
            }}>Remove</button>
          </div>
        </div>
      )}
      {msg && <p className="cf-sm-msg" role="status">{msg}</p>}
      {list.items.length === 0 ? <p className="cf-muted">No temporary files to clean.</p> : (
        <table className="cf-sm-table"><thead><tr><th /><th>Item</th><th>Size</th><th>Modified</th><th>Why</th></tr></thead>
          <tbody>{list.items.map((i) => (
            <tr key={i.id} className={i.in_use ? "cf-sm-locked" : ""}><td>{i.in_use
              ? <span title={i.reason} aria-label={`In use: ${i.reason}`}><Lock size={12} /></span>
              : <input type="checkbox" checked={s.sel.has(i.id)} onChange={() => s.toggle(i.id)}
                aria-label={`Select ${i.name}`} />}</td><td>{i.name}<br /><small className="cf-muted"><code>{i.path}</code></small></td>
              <td>{bytes(i.bytes)}</td><td>{fmtDate(i.modified)}</td><td>{i.in_use && <span className="cf-brief-pill running">In use</span>}
              <small> {i.reason}</small></td></tr>))}</tbody>
        </table>
      )}
    </div>
  );
}

/** Storage Manager: actual disk use by category, Trash, unused-asset review and temporary-file clean-up. */
export default function StorageManager({ onOpenTarget }: { onOpenTarget?: (t: WorkspaceTarget) => void } = {}) {
  const [tab, setTab] = useState<Tab>("overview");
  const [category, setCategory] = useState<string | null>(null);
  const [report, setReport] = useState<StorageReport | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [measuringModels, setMeasuringModels] = useState(true);
  // Studio data is measured first (fast); models and runtimes can hold >100,000 files, so they follow separately.
  const load = useCallback((alive: () => boolean, done?: () => void) => {
    api.storageReport(false).then((r) => {
      if (!alive()) return;
      setReport(r); setError(null); setMeasuringModels(true);
      return api.storageReport(true).then((full) => { if (alive()) setReport(full); });
    }).catch((e) => { if (alive()) setError(e instanceof Error ? e.message : String(e)); })
      .finally(() => { if (alive()) { setMeasuringModels(false); done?.(); } });
  }, []);
  const refresh = useCallback(() => {
    setLoading(true);
    load(() => true, () => setLoading(false));
  }, [load]);
  useEffect(() => {
    let live = true;
    load(() => live);
    return () => { live = false; };
  }, [load]);
  const trashCat = useMemo(() => report?.categories.find((c) => c.key === "trash"), [report]);
  const tabs: [Tab, string][] = [["overview", "Overview"], ["trash", `Trash${trashCat ? ` (${trashCat.count})` : ""}`],
    ["unused", "Unused assets"], ["temporary", "Temporary files"]];
  const openCategory = (key: string) => {
    if (key === "trash" || key === "temporary") { setTab(key); setCategory(null); return; }
    setCategory(key);
    setTab("category");
  };
  const catLabel = report?.categories.find((c) => c.key === category)?.label ?? category ?? "";
  const crumb = tab === "category" ? catLabel : tab === "overview" ? null : tabs.find(([id]) => id === tab)?.[1] ?? "";
  return (
    <section className="content cf-storage-manager" data-testid="storage-manager">
      <div className="welcome-row"><div>
        <div className="eyebrow"><HardDrive size={15} /> STORAGE MANAGER</div>
        <h1>Storage <span>Manager</span></h1>
        <p>Measured disk use, Trash and safe clean-up. Deleted items go to Trash first.</p>
      </div></div>
      <div className="cf-sm-tabs" role="tablist" aria-label="Storage Manager">
        {tabs.map(([id, label]) => (
          <button key={id} role="tab" aria-selected={tab === id} className={tab === id ? "active" : ""}
            onClick={() => { setTab(id); setCategory(null); }}>{label}</button>))}
      </div>
      {crumb && (
        <nav className="cf-sm-crumbs" aria-label="Breadcrumb">
          <button className="text-button" onClick={() => { setTab("overview"); setCategory(null); }}>Storage Manager</button>
          <ChevronRight size={13} />
          <button className="text-button" onClick={() => { setTab("overview"); setCategory(null); }}>Overview</button>
          <ChevronRight size={13} /><span aria-current="page">{crumb}</span>
        </nav>)}
      {error && <p className="cf-alert" role="alert">{error}</p>}
      {tab === "overview" && <Overview report={report} onRefresh={refresh} loading={loading}
        measuringModels={measuringModels} onOpen={openCategory} />}
      {tab === "category" && category && <CategoryInventory key={category} category={category} onChanged={refresh}
        onOpenTarget={onOpenTarget} />}
      {tab === "trash" && <TrashView onChanged={refresh} />}
      {tab === "unused" && <UnusedView onChanged={refresh} />}
      {tab === "temporary" && <TemporaryView onChanged={refresh} />}
    </section>
  );
}
