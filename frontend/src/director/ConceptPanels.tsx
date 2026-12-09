import { useEffect, useMemo, useState, type ReactNode } from "react";
import {
  CheckCircle2,
  Copy,
  Eye,
  GitCompareArrows,
  History,
  LoaderCircle,
  PencilLine,
  RefreshCw,
  RotateCcw,
  Sparkles,
  TriangleAlert,
  X,
} from "lucide-react";

import type { ConceptContent, ConceptItem, ConceptVersion } from "../types";
import {
  CONCEPT_FIELDS,
  charactersMissingFromNarrative,
  REFINE_SUGGESTIONS,
  SOURCE_LABELS,
  changedFields,
  fieldText,
  fromForm,
  toForm,
  versionLabel,
  wordDiff,
  type ConceptForm,
} from "./conceptUtils";

function when(value: string | null) {
  return value ? new Date(value).toLocaleString() : "";
}

/** Full-width overlay used for viewing, editing, refining and comparing concepts. */
function Panel({ title, subtitle, onClose, children, footer, wide }: {
  title: string; subtitle?: ReactNode; onClose: () => void; children: ReactNode; footer?: ReactNode; wide?: boolean;
}) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  return (
    <div className="cf-modal-backdrop" role="presentation">
      <div className={`cf-concept-panel ${wide ? "wide" : ""}`} role="dialog" aria-modal="true" aria-label={title}>
        <header className="cf-concept-panel-head">
          <div>
            <h2>{title}</h2>
            {subtitle && <small>{subtitle}</small>}
          </div>
          <button className="icon-button" aria-label="Close" onClick={onClose}><X size={18} /></button>
        </header>
        <div className="cf-concept-panel-body">{children}</div>
        {footer && <footer className="cf-concept-panel-foot">{footer}</footer>}
      </div>
    </div>
  );
}

function VersionBadges({ v }: { v: ConceptVersion }) {
  return (
    <span className="cf-cv-badges">
      <span className={`cf-cv-source ${v.source}`}>{SOURCE_LABELS[v.source]}</span>
      {v.current && <span className="cf-brief-pill">Current</span>}
      {v.approved && <span className="cf-brief-pill approved"><CheckCircle2 size={11} /> Approved</span>}
      {!v.approved && v.approved_at && <span className="cf-brief-pill">Previously approved</span>}
      {v.status === "proposed" && <span className="cf-brief-pill pending">Proposed — awaiting your decision</span>}
      {v.status === "rejected" && <span className="cf-brief-pill pending">Rejected</span>}
    </span>
  );
}

// ------------------------------------------------------------------ card

export function ConceptCard({
  item, canEdit, canApprove, busy, working, onView, onEdit, onRefine, onRegenerate, onDuplicate, onHistory, onReview,
  onApprove,
}: {
  item: ConceptItem;
  canEdit: boolean;
  canApprove: boolean;
  busy: boolean;
  working: "refine" | "regenerate" | null;
  onView: () => void;
  onEdit: () => void;
  onRefine: () => void;
  onRegenerate: (direction: string) => void;
  onDuplicate: () => void;
  onHistory: () => void;
  onReview: () => void;
  onApprove: () => void;
}) {
  const [regenOpen, setRegenOpen] = useState(false);
  const [direction, setDirection] = useState("");
  const current = item.current;
  if (!current) return null;
  const c = current.content;
  const approved = item.versions.find((v) => v.id === item.approved_version_id) ?? null;
  const currentIsApproved = !!approved && approved.id === current.id;

  return (
    <article className={`cf-concept ${currentIsApproved ? "selected" : ""}`} data-testid={`concept-${item.concept_id}`}>
      <div className="cf-concept-top">
        <span className="cf-concept-id">
          {item.concept_id} · v{current.version} · {SOURCE_LABELS[current.source]}
        </span>
        {currentIsApproved && <span className="cf-brief-pill approved"><CheckCircle2 size={12} /> Approved v{current.version}</span>}
      </div>
      <h3>{c.title}</h3>
      <p className="cf-concept-logline">{c.logline}</p>
      <p className="cf-concept-synopsis">{c.synopsis}</p>
      <dl>
        <dt>Tone</dt><dd>{c.tone}</dd>
        <dt>Visual style</dt><dd>{c.visual_style}</dd>
      </dl>
      <h4>Structure</h4>
      <ol>{c.structure.map((beat, i) => <li key={i}>{beat}</li>)}</ol>
      <h4>Key scenes</h4>
      <ul>{c.key_scenes.map((scene, i) => <li key={i}>{scene}</li>)}</ul>
      {(c.characters ?? []).length > 0 && (
        <>
          <h4>Characters</h4>
          <ul>{(c.characters ?? []).map((ch, i) => <li key={i}><strong>{ch.name}</strong>{ch.description && ` — ${ch.description}`}</li>)}</ul>
        </>
      )}
      {c.risks.length > 0 && (
        <>
          <h4>Risks & open questions</h4>
          <ul className="cf-risks">{c.risks.map((r, i) => <li key={i}>{r}</li>)}</ul>
        </>
      )}

      {working && (
        <div className="cf-cv-banner working">
          <LoaderCircle className="cf-spinner" size={14} />
          {working === "refine" ? "The AI is revising this concept…" : "The AI is writing a replacement for this concept…"}
        </div>
      )}
      {item.proposal && (
        <div className="cf-cv-banner proposal">
          <Sparkles size={14} />
          <span>AI revision v{item.proposal.version} is ready{item.proposal.summary && `: ${item.proposal.summary}`}</span>
          <button className="cf-stage-btn primary" onClick={onReview}>Review</button>
        </div>
      )}
      {approved && !currentIsApproved && (
        <div className="cf-cv-banner warn">
          <TriangleAlert size={14} />
          <span>Approved: v{approved.version}. The current v{current.version} is newer and not approved; production uses v{approved.version} until you approve again.</span>
        </div>
      )}

      {regenOpen && (
        <div className="cf-cv-regen">
          <p>Write a new {item.concept_id} with AI. The other concepts stay as they are, and the current {item.concept_id} stays in its version history.</p>
          <input placeholder="Optional direction for the new concept" value={direction} maxLength={2000}
            onChange={(e) => setDirection(e.target.value)} aria-label={`Direction for regenerating ${item.concept_id}`} />
          <div>
            <button className="cf-stage-btn primary" disabled={busy || !canEdit}
              onClick={() => { onRegenerate(direction); setRegenOpen(false); setDirection(""); }}>
              <RefreshCw size={13} /> Regenerate {item.concept_id}
            </button>
            <button className="cf-stage-btn" onClick={() => setRegenOpen(false)}>Cancel</button>
          </div>
        </div>
      )}

      <div className="cf-cv-actions" role="group" aria-label={`${item.concept_id} actions`}>
        <button className="cf-stage-btn" onClick={onView}><Eye size={13} /> View</button>
        <button className="cf-stage-btn" onClick={onEdit} disabled={!canEdit || busy}><PencilLine size={13} /> Edit</button>
        <button className="cf-stage-btn" onClick={onRefine} disabled={!canEdit || busy || !!item.proposal}><Sparkles size={13} /> Improve with AI</button>
        <button className="cf-stage-btn" onClick={() => setRegenOpen((o) => !o)} disabled={!canEdit || busy}><RefreshCw size={13} /> Regenerate</button>
        <button className="cf-stage-btn" onClick={onDuplicate} disabled={!canEdit || busy}><Copy size={13} /> Duplicate</button>
        <button className="cf-stage-btn" onClick={onHistory}><History size={13} /> Versions ({item.versions.length})</button>
      </div>
      {canApprove && !currentIsApproved && (
        <button className="primary-button cf-concept-select" onClick={onApprove} disabled={busy}
          title={`Select this concept: approve ${versionLabel(current)} for the production plan`}>
          <CheckCircle2 size={16} /> Select this concept (approve v{current.version})
        </button>
      )}
    </article>
  );
}

// ------------------------------------------------------------------ view

function ContentView({ content }: { content: ConceptContent }) {
  return (
    <div className="cf-cv-view">
      {CONCEPT_FIELDS.map((f) => {
        const text = fieldText(content, f.key);
        if (!text) return null;
        return (
          <section key={f.key}>
            <h4>{f.label}</h4>
            {f.key === "synopsis" || f.key === "title" || f.key === "logline" || f.key === "tone" || f.key === "visual_style"
              ? <p className="cf-cv-pre">{text}</p>
              : <ul>{text.split("\n").map((l, i) => <li key={i}>{l}</li>)}</ul>}
          </section>
        );
      })}
    </div>
  );
}

export function ConceptViewer({ version, onClose }: { version: ConceptVersion; onClose: () => void }) {
  return (
    <Panel title={`${versionLabel(version)} — ${version.content.title}`} onClose={onClose}
      subtitle={<><VersionBadges v={version} /> · {when(version.saved_at ?? version.created_at)}</>}>
      {version.summary && <p className="cf-muted-note">{version.summary}</p>}
      <ContentView content={version.content} />
    </Panel>
  );
}

// ------------------------------------------------------------------ edit

const EDITOR_HELP: Partial<Record<keyof ConceptContent, string>> = {
  structure: "One beat per line.",
  key_scenes: "One scene per line.",
  characters: "One character per line: Name: description",
  brief_alignment: "One per line: brief field: how the concept addresses it",
  risks: "One per line.",
};

export function ConceptEditor({ version, busy, error, onSave, onClose }: {
  version: ConceptVersion;
  busy: boolean;
  error: string;
  onSave: (content: ConceptContent, summary: string) => void;
  onClose: () => void;
}) {
  const initial = useMemo(() => toForm(version.content), [version]);
  const [form, setForm] = useState<ConceptForm>(initial);
  const [note, setNote] = useState("");
  const [confirmClose, setConfirmClose] = useState(false);
  const dirty = CONCEPT_FIELDS.some((f) => form[f.key] !== initial[f.key]);
  const narrativeChanged = form.synopsis !== initial.synopsis || form.logline !== initial.logline;
  const missing = narrativeChanged ? charactersMissingFromNarrative(form) : [];
  const set = (key: keyof ConceptContent, value: string) => setForm((f) => ({ ...f, [key]: value }));
  const close = () => (dirty ? setConfirmClose(true) : onClose());

  const field = (key: keyof ConceptContent, label: string, rows: number) => (
    <label className={`cf-cv-field ${key}`} key={key}>
      <span>{label}{EDITOR_HELP[key] && <small> — {EDITOR_HELP[key]}</small>}</span>
      {rows === 1
        ? <input value={form[key]} onChange={(e) => set(key, e.target.value)} aria-label={label} />
        : <textarea value={form[key]} rows={rows} onChange={(e) => set(key, e.target.value)} aria-label={label} />}
    </label>
  );

  return (
    <Panel wide title={`Edit ${version.concept_id}`} onClose={close}
      subtitle={<>Editing from v{version.version} ({SOURCE_LABELS[version.source]}). Saving creates a new version; v{version.version} and every earlier version are kept.</>}
      footer={confirmClose ? (
        <>
          <span className="cf-cv-unsaved">Discard your unsaved changes?</span>
          <button className="cf-stage-btn danger" onClick={onClose}>Discard changes</button>
          <button className="cf-stage-btn" onClick={() => setConfirmClose(false)}>Keep editing</button>
        </>
      ) : (
        <>
          {dirty && <span className="cf-cv-unsaved">Unsaved changes</span>}
          <input className="cf-cv-note" placeholder="What changed? (optional)" value={note} maxLength={500}
            onChange={(e) => setNote(e.target.value)} aria-label="Revision note" />
          <button className="cf-stage-btn" onClick={close}>Cancel</button>
          <button className="primary-button" disabled={!dirty || busy} onClick={() => onSave(fromForm(form), note)}>
            {busy ? <LoaderCircle className="cf-spinner" size={15} /> : <CheckCircle2 size={15} />} Save as new version
          </button>
        </>
      )}>
      {error && <div className="cf-alert" role="alert"><span>{error}</span></div>}
      {missing.length > 0 && (
        <div className="cf-cv-banner warn" data-testid="concept-consistency">
          <TriangleAlert size={14} />
          <span>
            The Characters list names {missing.join(", ")}, who {missing.length === 1 ? "is" : "are"} not in the narrative or
            summary any more. The production plan uses both, so update the Characters list (and the summary) if the story
            changed. You can still save as it is.
          </span>
        </div>
      )}
      <div className="cf-cv-editor">
        <div className="cf-cv-editor-main">
          {field("title", "Concept title", 1)}
          {field("logline", "Short summary (logline)", 2)}
          {field("synopsis", "Full narrative / story", 16)}
        </div>
        <div className="cf-cv-editor-side">
          {field("tone", "Tone and emotional direction", 2)}
          {field("visual_style", "Visual style", 3)}
          {field("structure", "Story structure", 5)}
          {field("key_scenes", "Key scenes", 5)}
          {field("characters", "Characters", 4)}
          {field("risks", "Risks and open questions", 3)}
          {field("brief_alignment", "Fit with the brief", 3)}
        </div>
      </div>
    </Panel>
  );
}

// ------------------------------------------------------------------ AI refinement

export function RefinePanel({ version, busy, error, onSubmit, onClose }: {
  version: ConceptVersion;
  busy: boolean;
  error: string;
  onSubmit: (instruction: string) => void;
  onClose: () => void;
}) {
  const [instruction, setInstruction] = useState("");
  return (
    <Panel title={`Improve ${version.concept_id} with AI`} onClose={onClose}
      subtitle={<>Works from the current version, v{version.version}: “{version.content.title}”.</>}
      footer={(
        <>
          <button className="cf-stage-btn" onClick={onClose}>Cancel</button>
          <button className="primary-button" disabled={!instruction.trim() || busy} onClick={() => onSubmit(instruction)}>
            <Sparkles size={15} /> Ask the AI for a revision
          </button>
        </>
      )}>
      {error && <div className="cf-alert" role="alert"><span>{error}</span></div>}
      <label className="cf-cv-field">
        <span>What should change?</span>
        <textarea rows={4} value={instruction} maxLength={2000} onChange={(e) => setInstruction(e.target.value)}
          aria-label="Instruction for the AI" placeholder="e.g. Make the ending more impactful." />
      </label>
      <div className="cf-cv-chips" aria-label="Suggestions">
        {REFINE_SUGGESTIONS.map((s) => (
          <button key={s} className="cf-cv-chip" onClick={() => setInstruction(s)}>{s}</button>
        ))}
      </div>
      <p className="cf-muted-note">
        The AI's revision arrives as a <strong>proposed version</strong>. Your current version is not changed until you
        accept the proposal; if you reject it, it is kept in the history marked rejected.
      </p>
    </Panel>
  );
}

// ------------------------------------------------------------------ diff

export function DiffView({ a, b, showUnchanged = false }: { a: ConceptVersion; b: ConceptVersion; showUnchanged?: boolean }) {
  const changed = new Set(changedFields(a.content, b.content));
  return (
    <div className="cf-cv-diff" data-testid="concept-diff">
      <p className="cf-muted-note">
        {versionLabel(a)} ({SOURCE_LABELS[a.source]}) → {versionLabel(b)} ({SOURCE_LABELS[b.source]}) ·{" "}
        {changed.size ? `${changed.size} field(s) changed` : "no differences"}
      </p>
      {CONCEPT_FIELDS.filter((f) => showUnchanged || changed.has(f.key)).map((f) => (
        <section key={f.key} className={changed.has(f.key) ? "changed" : ""}>
          <h4>{f.label}{!changed.has(f.key) && <small> (unchanged)</small>}</h4>
          <p className="cf-cv-pre">
            {wordDiff(fieldText(a.content, f.key), fieldText(b.content, f.key)).map((part, i) =>
              part.kind === "same" ? <span key={i}>{part.text}</span>
                : part.kind === "added" ? <ins key={i}>{part.text}</ins>
                  : <del key={i}>{part.text}</del>)}
          </p>
        </section>
      ))}
    </div>
  );
}

export function ProposalReview({ current, proposal, busy, onDecide, onClose }: {
  current: ConceptVersion;
  proposal: ConceptVersion;
  busy: boolean;
  onDecide: (accept: boolean) => void;
  onClose: () => void;
}) {
  const [showAll, setShowAll] = useState(false);
  return (
    <Panel wide title={`Review AI revision: ${versionLabel(proposal)}`} onClose={onClose}
      subtitle={<>Proposed {when(proposal.created_at)} from v{current.version} · {proposal.model_id}</>}
      footer={(
        <>
          <button className="cf-stage-btn" onClick={onClose}>Decide later</button>
          <button className="cf-stage-btn danger" disabled={busy} onClick={() => onDecide(false)}>Reject revision</button>
          <button className="primary-button" disabled={busy} onClick={() => onDecide(true)}>
            <CheckCircle2 size={15} /> Accept as v{proposal.version}
          </button>
        </>
      )}>
      <div className="cf-cv-proposal-meta">
        {proposal.instruction && <p><strong>You asked:</strong> {proposal.instruction}</p>}
        {proposal.summary && <p><strong>The AI says it changed:</strong> {proposal.summary}</p>}
      </div>
      <label className="cf-ack"><input type="checkbox" checked={showAll} onChange={(e) => setShowAll(e.target.checked)} /> Show unchanged fields</label>
      <DiffView a={current} b={proposal} showUnchanged={showAll} />
    </Panel>
  );
}

// ------------------------------------------------------------------ history

export function VersionHistory({ item, canEdit, canApprove, busy, onView, onRestore, onApprove, onDuplicate, onClose }: {
  item: ConceptItem;
  canEdit: boolean;
  canApprove: boolean;
  busy: boolean;
  onView: (v: ConceptVersion) => void;
  onRestore: (v: ConceptVersion) => void;
  onApprove: (v: ConceptVersion) => void;
  onDuplicate: (v: ConceptVersion) => void;
  onClose: () => void;
}) {
  const [picked, setPicked] = useState<number[]>([]);
  const [showAll, setShowAll] = useState(false);
  const toggle = (id: number) => setPicked((p) => (p.includes(id) ? p.filter((x) => x !== id) : [...p.slice(-1), id]));
  const chosen = item.versions.filter((v) => picked.includes(v.id)).sort((x, y) => x.version - y.version);
  const original = item.versions[item.versions.length - 1];

  return (
    <Panel wide title={`${item.concept_id} — version history`} onClose={onClose}
      subtitle="Every version is kept. Tick two versions to compare them.">
      <div className="cf-cv-history">
        <table>
          <thead>
            <tr><th>Compare</th><th>Version</th><th>Saved</th><th>Change</th><th>Status</th><th /></tr>
          </thead>
          <tbody>
            {item.versions.map((v) => (
              <tr key={v.id} className={v.status}>
                <td><input type="checkbox" checked={picked.includes(v.id)} onChange={() => toggle(v.id)}
                  aria-label={`Compare ${versionLabel(v)}`} /></td>
                <td><strong>v{v.version}</strong><br /><small>{v.content.title}</small></td>
                <td><small>{when(v.saved_at ?? v.created_at)}</small></td>
                <td>
                  <small>{v.summary}</small>
                  {v.instruction && <small className="cf-muted"> · Instruction: “{v.instruction}”</small>}
                </td>
                <td><VersionBadges v={v} /></td>
                <td className="cf-cv-row-actions">
                  <button className="cf-stage-btn" onClick={() => onView(v)}><Eye size={12} /> View</button>
                  {!v.current && v.status !== "proposed" && (
                    <button className="cf-stage-btn" disabled={!canEdit || busy} onClick={() => onRestore(v)}>
                      <RotateCcw size={12} /> Restore
                    </button>
                  )}
                  {v.status === "saved" && !v.approved && canApprove && (
                    <button className="cf-stage-btn" disabled={busy} onClick={() => onApprove(v)}>
                      <CheckCircle2 size={12} /> Approve v{v.version}
                    </button>
                  )}
                  {v.status !== "rejected" && (
                    <button className="cf-stage-btn" disabled={!canEdit || busy} onClick={() => onDuplicate(v)}><Copy size={12} /> Duplicate</button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {item.current && original && original.id !== item.current.id && picked.length === 0 && (
          <button className="cf-stage-btn" onClick={() => setPicked([original.id, item.current!.id])}>
            <GitCompareArrows size={13} /> Compare the original (v{original.version}) with the current version (v{item.current.version})
          </button>
        )}
        {chosen.length === 2 && (
          <>
            <label className="cf-ack"><input type="checkbox" checked={showAll} onChange={(e) => setShowAll(e.target.checked)} /> Show unchanged fields</label>
            <DiffView a={chosen[0]} b={chosen[1]} showUnchanged={showAll} />
          </>
        )}
        {chosen.length === 1 && <p className="cf-muted-note">Tick one more version to compare.</p>}
      </div>
    </Panel>
  );
}
