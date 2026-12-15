// Storage recommendation and setup choice (Part 9.5).
//
// New installations see a one-time card on the Dashboard; existing installations never do, and their locations are
// never changed. Settings always shows the same choices so anyone can revisit them. Recording a choice never moves a
// file: a move to another folder is shown as a separate migration plan and done with `cineforge-backend relocate`
// while CineForge is closed (the old folder is kept, and `rollback-location` goes back).
import { useEffect, useState } from "react";
import { CheckCircle2, Copy, FolderInput, HardDrive, LoaderCircle, XCircle } from "lucide-react";

import { api } from "../api/client";
import type { StorageDecision, StoragePlan, StorageSetupState } from "../types";

type Props = { mode: "prompt" | "settings" };

const SOURCE_TEXT: Record<string, string> = {
  default: "the default folder",
  "saved location": "a folder chosen earlier with relocate",
  portable: "portable mode (next to the program)",
  CINEFORGE_HOME: "the CINEFORGE_HOME environment variable",
  "command line": "the --home option",
  development: "the development folder",
};

function minutes(seconds: number): string {
  if (seconds < 60) return "under a minute";
  return `about ${Math.round(seconds / 60)} minute(s)`;
}

export function StorageSetup({ mode }: Props) {
  const [state, setState] = useState<StorageSetupState | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [custom, setCustom] = useState("");
  const [pending, setPending] = useState<{ decision: StorageDecision; target: string; plan: StoragePlan } | null>(null);
  const [done, setDone] = useState<{ text: string; plan: StoragePlan | null } | null>(null);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    let cancelled = false;
    // Promise.resolve() first: an older backend (or a test double) without this endpoint is a reading, not a crash.
    Promise.resolve().then(() => api.storageSetup()).then((s) => { if (!cancelled) setState(s); })
      .catch((err) => { if (!cancelled) setError(err instanceof Error ? err.message : "Storage setup unavailable."); });
    return () => { cancelled = true; };
  }, []);

  if (mode === "prompt" && (!state || !state.show_prompt) && !done) return null;

  const record = async (decision: StorageDecision, target?: string) => {
    setBusy(true);
    setError("");
    try {
      const r = await api.storageSetupDecide(decision, target);
      setState(r.state);
      setPending(null);
      const text = {
        keep: "Kept the current locations. Nothing was changed.",
        skip: "Skipped. The current locations stay as they are; you can come back to this in Settings.",
        accept: r.plan ? "Recommendation recorded. Nothing has been moved yet - see the move instructions below."
          : "Recommendation recorded. The current folder is already the recommended one, so nothing needs to move.",
        custom: r.plan ? "Custom location recorded. Nothing has been moved yet - see the move instructions below."
          : "Custom location recorded. It is the current folder, so nothing needs to move.",
      }[decision];
      setDone({ text, plan: r.plan });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not record the choice.");
    } finally {
      setBusy(false);
    }
  };

  const review = async (decision: StorageDecision, target: string) => {
    if (!state) return;
    if (!target.trim()) {
      setError("Type the full path of the folder, for example E:\\CineForgeData.");
      return;
    }
    if (target.trim() === state.root) {
      await record(decision, target.trim());
      return;
    }
    setBusy(true);
    setError("");
    try {
      setPending({ decision, target: target.trim(), plan: await api.storageSetupPlan(target.trim()) });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not check that folder.");
    } finally {
      setBusy(false);
    }
  };

  const copy = async (text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  };

  const rec = state?.recommendation;
  return (
    <div className={`cf-au-panel cf-storage-setup ${mode}`} data-testid={`storage-setup-${mode}`}
      data-tutorial={mode === "settings" ? "settings-storage-setup" : "storage-setup-prompt"}>
      <h2><HardDrive size={16} /> {mode === "prompt" ? "Where should CineForge keep your work?" : "Storage recommendations"}</h2>
      {error && <small className="cf-stage-error" role="alert">{error}</small>}
      {!state && !error && <small className="cf-muted"><LoaderCircle className="cf-spinner" size={12} /> Checking drives…</small>}
      {state && rec && (
        <>
          <p className="cf-muted">
            Current storage folder: <code>{state.root}</code> ({SOURCE_TEXT[state.source] ?? state.source}).
            {state.existing.existing && <> This is an existing installation ({state.existing.reasons.join("; ")}): its locations are kept unless you choose otherwise.</>}
          </p>
          {state.decision && (
            <p className="cf-muted" data-testid="storage-setup-decision">
              Recorded choice: <strong>{state.decision.decision}</strong>
              {state.decision.target ? <> → <code>{state.decision.target}</code></> : null} on {new Date(state.decision.at).toLocaleString()}.
            </p>
          )}
          <div className="cf-storage-rec">
            <strong>Recommended storage folder:</strong> <code>{rec.root}</code>
            <small>{rec.reason}</small>
          </div>
          <table className="cf-storage-table">
            <thead><tr><th>What</th><th>Drive type</th><th>Who sets it</th><th>Notes</th></tr></thead>
            <tbody>
              {rec.categories.map((c) => (
                <tr key={c.key}><td>{c.label}</td><td>{c.media}</td><td>{c.movable}</td><td>{c.note}</td></tr>
              ))}
            </tbody>
          </table>
          {rec.drives.length > 0 && (
            <small className="cf-muted">
              Drives found: {rec.drives.map((d) => `${d.drive} ${d.free_gb} GB free of ${d.total_gb} GB${d.system ? " (system)" : ""}`).join(" · ")}
            </small>
          )}
          {!pending && (
            <div className="cf-storage-actions">
              <button className="primary-button" disabled={busy} onClick={() => void review("accept", rec.root)}>
                <CheckCircle2 size={14} /> Accept recommended
              </button>
              <span className="cf-storage-custom">
                <label htmlFor={`storage-custom-${mode}`}>Custom folder</label>
                <input id={`storage-custom-${mode}`} value={custom} placeholder="E:\CineForgeData"
                  onChange={(e) => setCustom(e.target.value)} />
                <button className="secondary-button" disabled={busy} onClick={() => void review("custom", custom)}>
                  <FolderInput size={14} /> Check custom location
                </button>
              </span>
              <button className="secondary-button" disabled={busy} onClick={() => void record("keep")}>Keep current locations</button>
              <button className="secondary-button" disabled={busy} onClick={() => void record("skip")}>Skip for now</button>
            </div>
          )}
          {pending && (
            <div className="cf-storage-plan" role="dialog" aria-label="Confirm storage move" data-testid="storage-plan">
              <h3>Moving the studio to another folder</h3>
              <ul>
                <li><strong>From:</strong> <code>{pending.plan.source}</code></li>
                <li><strong>To:</strong> <code>{pending.plan.destination}</code></li>
                <li><strong>Files:</strong> {pending.plan.files.toLocaleString()} ({pending.plan.gb} GB; {pending.plan.excluded.join(" and ")} folders are not copied)</li>
                <li><strong>Free space at the destination:</strong> {pending.plan.free_gb ?? "drive not available"} GB</li>
                <li><strong>Estimated time:</strong> {minutes(pending.plan.estimate_seconds)}. <small>{pending.plan.estimate_note}</small></li>
                <li><strong>Before you move:</strong> {pending.plan.backup}</li>
                <li><strong>Validation:</strong> {pending.plan.validation}</li>
                <li><strong>Rollback:</strong> {pending.plan.rollback}</li>
              </ul>
              <ul className="cf-storage-checks">
                {pending.plan.checks.map((c) => (
                  <li key={c.text} className={c.ok ? "ok" : "bad"}>{c.ok ? <CheckCircle2 size={13} /> : <XCircle size={13} />} {c.text}</li>
                ))}
              </ul>
              <p className="cf-muted">Recording this choice does not move anything. The move happens only when you run the command shown next, with CineForge closed.</p>
              <div className="cf-storage-actions">
                <button className="primary-button" disabled={busy || !pending.plan.ready}
                  onClick={() => void record(pending.decision, pending.target)}>
                  Record this choice
                </button>
                <button className="secondary-button" onClick={() => setPending(null)}>Cancel</button>
              </div>
              {!pending.plan.ready && <small className="cf-stage-error">Fix the failed checks first, or choose another folder.</small>}
            </div>
          )}
          {done && (
            <div className="cf-success" data-testid="storage-setup-done">
              {done.text}
              {done.plan && (
                <div className="cf-storage-command">
                  <small>{done.plan.how}</small>
                  <code>{done.plan.command}</code>
                  <button className="secondary-button" onClick={() => void copy(done.plan!.command)}>
                    <Copy size={13} /> {copied ? "Copied" : "Copy command"}
                  </button>
                </div>
              )}
            </div>
          )}
        </>
      )}
    </div>
  );
}
