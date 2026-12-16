import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { AlertTriangle, LoaderCircle, Trash2, X } from "lucide-react";

import { api, type DeletePreview, type DeleteRef, type TrashResult } from "../api/client";
import { bytes } from "../utils/format";

const DETAIL_LABELS: Record<string, string> = {
  images: "images", videos: "video clips", audio: "audio files", documents: "documents", renders: "renders",
  approved_assets: "approved assets", shared_files_kept: "shared files kept", linked_designs_kept: "linked designs kept",
};

/** Confirmation for moving items to Trash. The server checks every item first (references, approvals, shared files,
 *  running jobs) and reports the exact space involved; nothing is removed until the person confirms. */
export function DeleteDialog({ items, title, onClose, onDeleted }: {
  items: DeleteRef[]; title?: string; onClose: () => void; onDeleted?: (r: TrashResult) => void;
}) {
  const [preview, setPreview] = useState<DeletePreview | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [working, setWorking] = useState(false);
  const [result, setResult] = useState<TrashResult | null>(null);
  const closeRef = useRef<() => void>(onClose);

  useEffect(() => {
    let live = true;
    api.deletePreview(items).then((p) => { if (live) setPreview(p); })
      .catch((e) => { if (live) setError(e instanceof Error ? e.message : String(e)); });
    return () => { live = false; };
  }, [items]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape" && !working) { e.stopPropagation(); closeRef.current(); } };
    window.addEventListener("keydown", onKey, true);
    return () => window.removeEventListener("keydown", onKey, true);
  }, [working]);

  const confirm = async () => {
    setWorking(true);
    try {
      setResult(await api.moveToTrash(items));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setWorking(false);
    }
  };

  // the studio reloads only when the dialog closes, so the result stays readable
  const close = () => { if (result) onDeleted?.(result); onClose(); };
  useEffect(() => { closeRef.current = close; });
  const ok = preview?.items.filter((i) => i.ok) ?? [];
  const refused = preview?.items.filter((i) => !i.ok) ?? [];
  const single = preview?.items.length === 1 ? preview.items[0] : null;
  return createPortal(
    <div className="cf-modal-backdrop" onMouseDown={(e) => { if (e.target === e.currentTarget && !working) close(); }}>
      <div className="cf-modal cf-delete-dialog" role="alertdialog" aria-modal="true" aria-label={title ?? "Move to Trash"}
        data-testid="delete-dialog">
        <div className="cf-modal-header">
          <div><span className="eyebrow"><Trash2 size={14} /> MOVE TO TRASH</span><h2>{title ?? "Delete"}</h2></div>
          <button className="icon-button" aria-label="Close" onClick={close} disabled={working}><X size={16} /></button>
        </div>
        {result ? (
          <div className="cf-delete-result" role="status">
            <p><strong>{result.trashed.length} item(s) moved to Trash</strong> ({bytes(result.bytes)}). You can restore them
              from Storage Manager → Trash. Disk space is freed when you delete them permanently or empty the Trash.</p>
            {result.refused.length > 0 && <p className="cf-progress-warn">{result.refused.length} item(s) were kept:
              {" "}{result.refused.map((r) => `${r.label || r.id}: ${r.reason}`).join(" ")}</p>}
            <div className="cf-form-actions"><button className="primary-button" onClick={close}>Done</button></div>
          </div>
        ) : error ? (
          <p className="cf-alert" role="alert">{error}</p>
        ) : !preview ? (
          <p className="cf-muted"><LoaderCircle className="cf-spinner" size={16} /> Checking what can be deleted…</p>
        ) : (
          <>
            {single?.kind === "project" && single.ok && (
              <div className="cf-delete-project">
                <p>Project <strong>{single.label}</strong> and everything in it:</p>
                <ul>{Object.entries(single.details).filter(([k, v]) => DETAIL_LABELS[k] && Number(v) > 0)
                  .map(([k, v]) => <li key={k}>{String(v)} {DETAIL_LABELS[k]}</li>)}</ul>
              </div>
            )}
            {ok.length > 0 && (
              <ul className="cf-delete-list" aria-label="Will be moved to Trash">
                {ok.slice(0, 30).map((i) => (
                  <li key={`${i.kind}-${i.id}`}>
                    <span>{i.label}</span><small>{i.type}{i.project ? ` · ${i.project}` : ""} · {bytes(i.bytes)}</small>
                    {i.warnings.map((w) => <small key={w} className="cf-progress-warn">{w}</small>)}
                  </li>
                ))}
                {ok.length > 30 && <li><small>…and {ok.length - 30} more</small></li>}
              </ul>
            )}
            {refused.length > 0 && (
              <div className="cf-delete-refused" aria-label="Kept">
                <p><AlertTriangle size={14} /> {refused.length} item(s) cannot be deleted and will be kept:</p>
                <ul>{refused.slice(0, 20).map((i) => <li key={`${i.kind}-${i.id}`}><span>{i.label || i.id}</span> — {i.reason}</li>)}</ul>
              </div>
            )}
            <p className="cf-delete-summary" data-testid="delete-summary">
              {ok.length ? <>Move <strong>{ok.length}</strong> item(s) to Trash, <strong>{bytes(preview.bytes)}</strong>.
                They can be restored from Storage Manager → Trash.</> : "Nothing here can be deleted."}
            </p>
            <div className="cf-form-actions">
              <button className="cf-cancel-button" onClick={onClose} disabled={working}>Cancel</button>
              <button className="danger-button" onClick={confirm} disabled={working || ok.length === 0}>
                {working ? <LoaderCircle className="cf-spinner" size={15} /> : <Trash2 size={15} />} Move to Trash
              </button>
            </div>
          </>
        )}
      </div>
    </div>,
    document.body,
  );
}

/** Small delete control for one item or a selection; opens the confirmation dialog. */
export default function DeleteButton({ items, label = "Delete", title, onDeleted, disabled, className }: {
  items: DeleteRef[]; label?: string; title?: string; onDeleted?: (r: TrashResult) => void; disabled?: boolean;
  className?: string;
}) {
  // the selection is frozen when the dialog opens, so a studio refreshing in the background cannot change it
  const [frozen, setFrozen] = useState<DeleteRef[] | null>(null);
  return (
    <>
      <button className={className ?? "cf-stage-btn cf-delete-btn"} disabled={disabled || items.length === 0}
        onClick={() => setFrozen([...items])} aria-label={title ?? label} title={title ?? label}>
        <Trash2 size={12} /> {label}
      </button>
      {frozen && <DeleteDialog items={frozen} title={title} onClose={() => setFrozen(null)} onDeleted={onDeleted} />}
    </>
  );
}
