import { useState } from "react";
import { AlertTriangle, Check, ChevronDown, ChevronUp, Columns2, RotateCcw, ShieldCheck, ShieldX, X } from "lucide-react";

import { API_URL } from "../api/client";
import DeleteButton from "./DeleteDialog";
import type { ConsistencyResult, ImageAsset, ImageModel, ImageProfile, RegenerationReason } from "../types";

const STATE_LABEL: Record<string, string> = {
  generated: "Generated",
  technically_validated: "Technically validated",
  reference_checked: "Reference checked",
  awaiting_review: "Awaiting your review",
  approved: "Approved",
  rejected: "Rejected",
  technical_failed: "Technical check failed",
};

const REGENERATION_REASONS: { key: RegenerationReason; label: string }[] = [
  { key: "corrupted", label: "Corrupted / noise / broken" },
  { key: "anatomy", label: "Distorted face, hands or body" },
  { key: "identity", label: "Doesn't match a reference" },
  { key: "composition", label: "Wrong framing or layout" },
  { key: "lighting", label: "Wrong lighting or mood" },
  { key: "other", label: "Something else (new seed only)" },
];

type Generation = {
  model?: string; checkpoint?: string; duration_ms?: number;
  settings?: { steps?: number; cfg?: number; sampler?: string; scheduler?: string };
  cache_reset?: { waited_ms: number } | null;
};

type SpecRef = { name: string; adapter?: string; weight?: number; kind?: string };

function consistencyLine(c: ConsistencyResult): string {
  if (c.verdict === "consistent") return `consistent ${c.consistency ?? ""}`;
  if (c.verdict === "drift") return `looks different — ${c.differences ?? ""}`;
  if (c.verdict === "absent") return "not visible";
  if (c.verdict === "contested") return `reviewers disagree — vision: ${c.vision_verdict}, image match ${c.embedding_similarity?.toFixed(2)}`;
  if (c.job_status === "failed") return `check did not finish — not verified${c.error ? ` (${c.error})` : ""}`;
  return "checking…";
}

type Props = {
  asset: ImageAsset;
  locked: boolean;
  working: boolean;
  compareSelected: boolean;
  onEnlarge: (id: number) => void;
  onReview: (decision: "approve" | "reject", acknowledge: boolean) => void;
  onRegenerate: (reason: RegenerationReason, identity: string | null, model: string | null, profile: string | null) => void;
  models?: ImageModel[];
  profiles?: ImageProfile[];
  onToggleCompare: () => void;
  /** Reload after this variant was moved to Trash (Storage Manager). */
  onDeleted?: () => void;
};

export default function ImageVariantCard({ asset: a, locked, working, compareSelected, onEnlarge, onReview, onRegenerate, onToggleCompare, models = [], profiles = [], onDeleted }: Props) {
  const [details, setDetails] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [regenOpen, setRegenOpen] = useState(false);
  const [reason, setReason] = useState<RegenerationReason>("anatomy");
  const [identity, setIdentity] = useState<string>("");
  const [newModel, setNewModel] = useState<string>("");
  const [newProfile, setNewProfile] = useState<string>("");
  const review = a.review;
  const tech = review?.technical ?? null;
  const gen = (a.generation ?? {}) as Generation;
  const refs: SpecRef[] = a.reference_settings ?? [];
  const refNames = a.references?.map((r) => r.identity) ?? [];
  const blocked = !!review && !review.can_approve && a.status !== "approved";
  const needsAck = (review?.needs_acknowledgement.length ?? 0) > 0;

  function approve() {
    if (needsAck) setConfirming(true);
    else onReview("approve", false);
  }

  return (
    <figure className={`cf-variant ${a.status} ${review?.state === "technical_failed" ? "broken" : ""}`}>
      <img src={`${API_URL}/api/assets/${a.id}/file`} alt={`${a.shot_id} variant ${a.variant}`} loading="lazy" onClick={() => onEnlarge(a.id)} />
      <figcaption>
        <span>v{a.variant} · {a.model_name ?? "model not recorded"} · seed {a.seed}{a.width ? ` · ${a.width}×${a.height}` : ""}</span>
        <span className={`cf-brief-pill ${a.status === "approved" ? "approved" : a.status === "rejected" ? "pending" : ""}`}>{a.status}</span>
      </figcaption>
      {review && (
        <div className="cf-img-review">
          <span className={`cf-img-state ${review.state}`}>{STATE_LABEL[review.state] ?? review.state}</span>
          {tech && (
            <small className={tech.status === "failed" ? "cf-err-count" : tech.status === "warning" ? "cf-img-warn" : "cf-muted"}
              title={tech.reasons.join(" ") || "File decodes, is not blank and is not corrupted noise."}>
              {tech.status === "failed" ? <ShieldX size={12} /> : tech.status === "warning" ? <AlertTriangle size={12} /> : <ShieldCheck size={12} />}
              {" "}Technical: {tech.status}{tech.reasons.length ? ` — ${tech.reasons[0]}` : ""}
            </small>
          )}
          {review.approved_before_validation && (
            <small className="cf-muted">Approved before these checks existed — the approval is kept as you made it.</small>
          )}
        </div>
      )}
      {refNames.length > 0 && <small className="cf-muted">Reference: {refNames.join(", ")}</small>}
      {(a.consistency?.length ?? 0) > 0 && <small className="cf-muted cf-img-advisory">Reference consistency (advisory):</small>}
      {a.consistency?.map((c) => (
        <small key={c.identity} title={c.differences || c.error || ""}
          className={c.verdict === "drift" || c.verdict === "contested" || c.job_status === "failed" ? "cf-err-count" : "cf-muted"}>
          {c.identity}: {consistencyLine(c)}
          {c.verdict !== "contested" && c.embedding_similarity != null && ` · match ${c.embedding_similarity.toFixed(2)}`}
        </small>
      ))}
      {details && (
        <div className="cf-img-details" data-testid={`details-${a.id}`}>
          <dl>
            <dt>Shot</dt><dd>{a.shot_id} · version {a.variant}</dd>
            <dt>Model</dt><dd>{a.model_name ?? gen.model ?? "—"}{gen.checkpoint ? ` (${gen.checkpoint})` : ""}</dd>
            <dt>Sampling</dt><dd>{gen.settings ? `${gen.settings.steps} steps · CFG ${gen.settings.cfg} · ${gen.settings.sampler} ${gen.settings.scheduler ?? ""}` : "—"}</dd>
            <dt>Seed</dt><dd>{a.seed}</dd>
            <dt>Time</dt><dd>{gen.duration_ms ? `${(gen.duration_ms / 1000).toFixed(1)} s` : "—"}{gen.cache_reset ? " (incl. ComfyUI cache reset)" : ""}</dd>
            <dt>References</dt><dd>{refs.length ? refs.map((r) => `${r.name}${r.adapter === "face" ? " (face)" : ""} ${r.weight}`).join(", ") : "none"}</dd>
            {tech && <><dt>Validation</dt><dd>{tech.status}{tech.reasons.map((r) => <div key={r}>{r}</div>)}{tech.notes?.map((n) => <div key={n} className="cf-muted">{n}</div>)}
              <div className="cf-muted">chroma noise {tech.metrics.chroma_hf} · edge share {tech.metrics.edgy_share} · contrast {tech.metrics.std}</div></dd></>}
            {review?.approval && <><dt>Approval</dt><dd>{review.approval.by} · {new Date(review.approval.at).toLocaleString()} · file {review.approval.sha256.slice(0, 12)}…
              {review.approval.acknowledged.length > 0 && <div className="cf-muted">Acknowledged: {review.approval.acknowledged.join(" ")}</div>}</dd></>}
            {a.regeneration && <><dt>Regenerated</dt><dd>from v{a.regeneration.from_variant} — {a.regeneration.reason}{a.regeneration.to_model && a.regeneration.from_model !== a.regeneration.to_model ? ` (model switched)` : ""}{a.regeneration.adjustments.map((n) => <div key={n} className="cf-muted">{n}</div>)}</dd></>}
            {a.review_note && <><dt>Note</dt><dd>{a.review_note}</dd></>}
          </dl>
        </div>
      )}
      {confirming && (
        <div className="cf-img-confirm" role="alertdialog" aria-label="Confirm approval">
          <strong>Look before you approve</strong>
          {review?.needs_acknowledgement.map((n) => <small key={n}>{n}</small>)}
          <div className="cf-variant-actions">
            <button className="cf-stage-btn primary" disabled={working} onClick={() => { setConfirming(false); onReview("approve", true); }}>
              <Check size={12} /> I looked at it — approve
            </button>
            <button className="cf-stage-btn" onClick={() => setConfirming(false)}>Cancel</button>
          </div>
        </div>
      )}
      {regenOpen && (
        <div className="cf-img-confirm" role="dialog" aria-label="Regenerate image">
          <strong>Regenerate image</strong>
          <small>Previous: v{a.variant} · {a.model_name ?? "model not recorded"} · seed {a.seed}
            {gen.settings ? ` · ${gen.settings.steps} steps, CFG ${gen.settings.cfg}, ${gen.settings.sampler}` : ""}</small>
          <label className="cf-img-field"><span>What is wrong?</span>
            <select aria-label="Regeneration reason" value={reason} onChange={(e) => setReason(e.target.value as RegenerationReason)}>
              {REGENERATION_REASONS.map((r) => <option key={r.key} value={r.key}>{r.label}</option>)}
            </select>
          </label>
          {reason === "identity" && refs.length > 0 && (
            <select aria-label="Which reference" value={identity} onChange={(e) => setIdentity(e.target.value)}>
              <option value="">All references</option>
              {refs.map((r) => <option key={r.name} value={r.name}>{r.name}</option>)}
            </select>
          )}
          {models.length > 0 && (
            <label className="cf-img-field"><span>Model</span>
              <select aria-label="Regeneration model" value={newModel} onChange={(e) => setNewModel(e.target.value)}>
                <option value="">Keep {a.model_name ?? "the same model"}</option>
                {models.filter((m) => m.selectable && m.key !== a.model_key).map((m) => <option key={m.key} value={m.key}>Switch to {m.display_name}</option>)}
              </select>
            </label>
          )}
          {profiles.length > 0 && (
            <label className="cf-img-field"><span>Quality</span>
              <select aria-label="Regeneration quality profile" value={newProfile} onChange={(e) => setNewProfile(e.target.value)}>
                <option value="">Keep the same profile</option>
                {profiles.map((p) => <option key={p.key} value={p.key}>{p.label}</option>)}
              </select>
            </label>
          )}
          {refs.length > 0 && <small className="cf-muted">References kept: {refs.map((r) => `${r.name}${r.kind ? ` (${r.kind})` : ""}`).join(", ")}</small>}
          <small className="cf-muted">
            A new seed is chosen automatically; resolution follows the quality profile.
            {newModel ? " Sampling settings come from the new model's own validated configuration — the previous model's are not transferred." : ""}
            {" "}Only the settings related to the problem change; this version stays in history.
          </small>
          <div className="cf-variant-actions">
            <button className="cf-stage-btn primary" disabled={working} onClick={() => {
              setRegenOpen(false);
              onRegenerate(reason, reason === "identity" && identity ? identity : null, newModel || null, newProfile || null);
            }}>
              <RotateCcw size={12} /> Regenerate
            </button>
            <button className="cf-stage-btn" onClick={() => setRegenOpen(false)}>Cancel</button>
          </div>
        </div>
      )}
      <div className="cf-variant-actions wrap">
        {!locked && a.status !== "approved" && (
          <button className="cf-stage-btn primary" disabled={working || blocked} onClick={approve}
            title={blocked ? review!.approval_blockers.join(" ") : needsAck ? "Needs you to look at it first" : "Approve this exact version"}>
            <Check size={12} /> Approve
          </button>
        )}
        {!locked && a.status !== "rejected" && (
          <button className="cf-stage-btn" disabled={working} onClick={() => onReview("reject", false)}><X size={12} /> Reject</button>
        )}
        {!locked && a.status !== "approved" && onDeleted && (
          <DeleteButton items={[{ kind: "asset", id: a.id }]} title="Move this image to Trash" onDeleted={onDeleted} />
        )}
        {!locked && (a.generation as { provider?: string })?.provider !== "text_card" && (
          <button className="cf-stage-btn" disabled={working} onClick={() => setRegenOpen((v) => !v)}><RotateCcw size={12} /> Regenerate</button>
        )}
        <button className={`cf-stage-btn ${compareSelected ? "primary" : ""}`} onClick={onToggleCompare} aria-pressed={compareSelected}>
          <Columns2 size={12} /> Compare
        </button>
        <button className="cf-stage-btn" onClick={() => setDetails((v) => !v)} aria-expanded={details}>
          {details ? <ChevronUp size={12} /> : <ChevronDown size={12} />} Details
        </button>
      </div>
      {blocked && <small className="cf-err-count cf-img-blocker">{review!.approval_blockers[0]}</small>}
    </figure>
  );
}
