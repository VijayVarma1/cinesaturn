import { useCallback, useEffect, useRef, useState } from "react";
import { Activity, LoaderCircle, X } from "lucide-react";

import { api, type JobEntry, type JobList, type WorkspaceTarget } from "../api/client";
import ProgressBar from "./ProgressBar";

const DISMISSED_KEY = "cineforge.jobs.dismissed.v1"; // gitleaks:allow (localStorage key name, not a credential)
const FAST_MS = 2000;
const SLOW_MS = 15000;

function loadDismissed(): string[] {
  try {
    const v = JSON.parse(window.localStorage.getItem(DISMISSED_KEY) ?? "[]");
    return Array.isArray(v) ? v.slice(-300) : [];
  } catch {
    return [];
  }
}

/** Top-bar tray for every running and recently finished operation, read from the backend's job records, so it
 *  survives navigation and refreshes. Dismissing hides a finished entry here only; job history is not changed. */
export default function ActiveJobs({ onOpen }: { onOpen: (target: WorkspaceTarget) => void }) {
  const [open, setOpen] = useState(false);
  const [data, setData] = useState<JobList | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [dismissed, setDismissed] = useState<string[]>(loadDismissed);
  const [confirmCancel, setConfirmCancel] = useState<string | null>(null);
  const [cancelling, setCancelling] = useState<string | null>(null);
  const root = useRef<HTMLDivElement>(null);

  const load = useCallback(() => api.jobs().then((d) => { setData(d); setError(null); })
    .catch((e) => setError(e instanceof Error ? e.message : String(e))), []);

  const active = data?.active ?? 0;
  useEffect(() => {
    void load();
    const t = window.setInterval(() => void load(), active > 0 || open ? FAST_MS : SLOW_MS);
    return () => window.clearInterval(t);
  }, [load, active, open]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") { e.stopPropagation(); setOpen(false); } };
    const onDown = (e: MouseEvent) => { if (root.current && !root.current.contains(e.target as Node)) setOpen(false); };
    window.addEventListener("keydown", onKey, true);
    document.addEventListener("mousedown", onDown);
    return () => { window.removeEventListener("keydown", onKey, true); document.removeEventListener("mousedown", onDown); };
  }, [open]);

  const dismiss = (ids: string[]) => {
    const next = [...new Set([...dismissed, ...ids])].slice(-300);
    setDismissed(next);
    try { window.localStorage.setItem(DISMISSED_KEY, JSON.stringify(next)); } catch { /* storage unavailable */ }
  };
  const cancel = async (job: JobEntry) => {
    setCancelling(job.id);
    try { await api.cancelJob(job.id); await load(); }        // the list shows the backend's confirmed state
    catch (e) { setError(e instanceof Error ? e.message : String(e)); }
    finally { setCancelling(null); setConfirmCancel(null); }
  };

  const items = (data?.items ?? []).filter((j) => j.active || !dismissed.includes(j.id));
  const finished = items.filter((j) => !j.active);
  return (
    <div className="cf-jobs" ref={root}>
      <button className={`icon-button cf-jobs-button ${open ? "active" : ""} ${active ? "busy" : ""}`}
        aria-haspopup="dialog" aria-expanded={open} title="Processing"
        aria-label={active ? `Processing, ${active} running` : "Processing"} onClick={() => setOpen((o) => !o)}>
        {active ? <LoaderCircle className="cf-spinner" size={19} /> : <Activity size={19} />}
        {active > 0 && <span className="cf-notify-badge cf-jobs-badge" data-testid="jobs-badge">{active}</span>}
      </button>
      {open && (
        <div className="cf-notify-panel cf-jobs-panel" role="dialog" aria-label="Processing" data-testid="jobs-panel">
          <header className="cf-notify-head">
            <strong>Processing</strong>
            <button className="text-button" disabled={!finished.length} onClick={() => dismiss(finished.map((j) => j.id))}>
              Clear finished</button>
          </header>
          <div className="cf-notify-list">
            {error && !data ? <p className="cf-notify-empty" role="alert">Could not read job status: {error}</p>
              : !data ? <p className="cf-notify-empty"><LoaderCircle className="cf-spinner" size={16} /> Loading…</p>
              : items.length === 0 ? <p className="cf-notify-empty" data-testid="jobs-empty">Nothing is running. Generation,
                renders, backups and installs appear here with their real progress.</p>
              : items.map((j) => (
                <div key={j.id} className="cf-jobs-item" data-testid={`job-${j.id}`}>
                  <div className="cf-jobs-title">
                    <button className="cf-jobs-open" onClick={() => { setOpen(false); onOpen(j.target); }}
                      title={`Open ${j.module}`}><strong>{j.operation}</strong>
                      <small>{j.module}{j.project ? ` · ${j.project}` : ""}</small></button>
                    {!j.active && <button className="icon-button" aria-label={`Dismiss ${j.operation}`} title="Dismiss"
                      onClick={() => dismiss([j.id])}><X size={14} /></button>}
                  </div>
                  <ProgressBar job={j} compact />
                  {j.items.length > 1 && (
                    <details className="cf-jobs-items"><summary>{j.items.length} items</summary>
                      <ul>{j.items.map((it, n) => <li key={n} className={`s-${it.status}`}>{it.label}: {it.status}</li>)}</ul>
                    </details>)}
                  {j.can_cancel && (confirmCancel === j.id ? (
                    <div className="cf-jobs-cancel" role="alertdialog" aria-label="Confirm cancel">
                      <small>Cancel this {j.operation.toLowerCase()}? Work in progress is discarded; finished and approved
                        work is kept.</small>
                      <button className="text-button" onClick={() => setConfirmCancel(null)}>Keep running</button>
                      <button className="danger-button small" disabled={cancelling === j.id} onClick={() => void cancel(j)}>
                        {cancelling === j.id ? "Cancelling…" : "Cancel it"}</button>
                    </div>
                  ) : <button className="text-button cf-jobs-cancel-btn" onClick={() => setConfirmCancel(j.id)}>Cancel</button>)}
                </div>
              ))}
          </div>
        </div>
      )}
    </div>
  );
}
