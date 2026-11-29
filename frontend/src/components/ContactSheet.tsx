import { useEffect, useState } from "react";
import { LoaderCircle } from "lucide-react";

import { api, API_URL } from "../api/client";
import type { ContactSheetView } from "../types";

// Phase 11.8: one frame per second of a final render, with the moments worth a look marked.
// Approving a film needs a person to confirm they looked through it (owner review of project #22).
type Props = { projectId: number; renderId: string; onSeen: (seen: boolean) => void; seen: boolean };

export default function ContactSheet({ projectId, renderId, onSeen, seen }: Props) {
  const [sheet, setSheet] = useState<ContactSheetView | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [onlyMarked, setOnlyMarked] = useState(false);

  useEffect(() => {
    let live = true;
    api.contactSheet(projectId, renderId)
      .then((s) => live && setSheet(s))
      .catch((e: Error) => live && setError(e.message));
    return () => { live = false; };
  }, [projectId, renderId]);

  if (error) return <p className="cf-stage-error">Contact sheet: {error}</p>;
  if (!sheet) return <p className="cf-muted"><LoaderCircle className="cf-spinner" size={12} /> Making the contact sheet (one frame per second)…</p>;
  const s = sheet.summary;
  const shown = onlyMarked ? sheet.seconds.filter((x) => x.marks.length) : sheet.seconds;
  return (
    <div className="cf-contact" aria-label="Contact sheet">
      <p className={s.marked ? "cf-ed-warning" : "cf-ok"}>
        {s.total} s · {s.clip} s moving clip · {s.still} s still · {s.frozen} s frozen · <strong>{s.marked} s marked</strong>
        {sheet.reviewed_at && ` · looked through ${new Date(sheet.reviewed_at).toLocaleString()}`}
      </p>
      <label className="cf-contact-filter">
        <input type="checkbox" checked={onlyMarked} onChange={(e) => setOnlyMarked(e.target.checked)} /> Only marked seconds
      </label>
      <div className="cf-contact-grid">
        {shown.map((x) => (
          <figure key={x.index} className={`cf-contact-cell ${x.marks.length ? "marked" : ""} ${x.source}`}
            title={x.marks.join("\n") || `${x.t} s`}>
            <img src={`${API_URL}${x.image}`} alt={`${x.t} s`} loading="lazy" />
            <figcaption>{x.t.toFixed(0)} s{x.shot_id ? ` · ${x.shot_id}` : ""} · {x.source}</figcaption>
            {x.marks.map((m) => <small key={m}>{m}</small>)}
          </figure>
        ))}
      </div>
      {!sheet.reviewed_at && (
        <label className="cf-contact-confirm">
          <input type="checkbox" checked={seen} onChange={(e) => onSeen(e.target.checked)} />
          I looked through the whole contact sheet, including every marked second
        </label>
      )}
    </div>
  );
}
