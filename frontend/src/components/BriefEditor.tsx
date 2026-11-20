import { useEffect, useState } from "react";
import { CheckCircle2, History, LoaderCircle, Lock, Save } from "lucide-react";

import { api, ApiValidationError, type FieldErrors } from "../api/client";
import type { Brief, BriefField, BriefValue, BriefVersion } from "../types";

type Props = {
  projectId: number;
  readOnly?: boolean;
  onSaved?: () => void;
};

type Draft = Record<string, string>;

function toDraft(brief: Brief): Draft {
  const draft: Draft = {};
  for (const field of brief.fields) {
    const value = brief.data[field.key];
    if (value === undefined) draft[field.key] = "";
    else if (Array.isArray(value)) draft[field.key] = value.join("\n");
    else draft[field.key] = String(value);
  }
  return draft;
}

function fromDraft(fields: BriefField[], draft: Draft): Record<string, BriefValue> {
  const data: Record<string, BriefValue> = {};
  for (const field of fields) {
    const raw = (draft[field.key] ?? "").trim();
    if (!raw) continue;
    if (field.type === "list") data[field.key] = raw.split("\n").map((l) => l.trim()).filter(Boolean);
    else if (field.type === "number") data[field.key] = Number(raw);
    else data[field.key] = raw;
  }
  return data;
}

export default function BriefEditor({ projectId, readOnly = false, onSaved }: Props) {
  const [brief, setBrief] = useState<Brief | null>(null);
  const [draft, setDraft] = useState<Draft>({});
  const [notes, setNotes] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({});
  const [savedMessage, setSavedMessage] = useState("");
  const [versions, setVersions] = useState<BriefVersion[] | null>(null);

  useEffect(() => {
    let cancelled = false;
    api
      .getBrief(projectId)
      .then((data) => {
        if (cancelled) return;
        setBrief(data);
        setDraft(toDraft(data));
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof Error ? err.message : "Unable to load brief.");
      });
    return () => {
      cancelled = true;
    };
  }, [projectId]);

  async function save(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!brief) return;
    setSaving(true);
    setError("");
    setFieldErrors({});
    setSavedMessage("");
    try {
      const saved = await api.saveBrief(projectId, fromDraft(brief.fields, draft), notes);
      setBrief(saved);
      setDraft(toDraft(saved));
      setNotes("");
      setVersions(null);
      setSavedMessage(`Saved as version ${saved.version}.`);
      onSaved?.();
    } catch (err) {
      if (err instanceof ApiValidationError) setFieldErrors(err.fieldErrors);
      setError(err instanceof Error ? err.message : "Unable to save brief.");
    } finally {
      setSaving(false);
    }
  }

  async function showHistory() {
    try {
      setVersions(await api.getBriefVersions(projectId));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to load history.");
    }
  }

  if (!brief) {
    return (
      <div className="cf-stage-loading">
        {error ? <span className="cf-stage-error">{error}</span> : <LoaderCircle className="cf-spinner" size={20} />}
      </div>
    );
  }

  const missing = new Set(brief.missing_required);

  return (
    <form className="cf-brief" onSubmit={save}>
      <div className="cf-brief-status">
        <span>
          {brief.version === 0 ? "No brief saved yet" : `Version ${brief.version}`}
          {brief.source === "ai" && " · AI draft"}
        </span>
        {brief.approved_at ? (
          <span className="cf-brief-pill approved"><Lock size={12} /> Approved</span>
        ) : brief.complete ? (
          <span className="cf-brief-pill complete"><CheckCircle2 size={12} /> Complete</span>
        ) : (
          <span className="cf-brief-pill pending">{brief.missing_required.length} required field(s) missing</span>
        )}
      </div>

      {brief.fields.map((field) => {
        const id = `brief-${field.key}`;
        const value = draft[field.key] ?? "";
        const set = (v: string) => setDraft((d) => ({ ...d, [field.key]: v }));
        return (
          <div key={field.key} className={`cf-brief-field ${fieldErrors[field.key] ? "has-error" : ""}`}>
            <label htmlFor={id}>
              {field.label}
              {field.required && <span className={missing.has(field.key) ? "cf-req missing" : "cf-req"}> *</span>}
            </label>
            {field.type === "textarea" ? (
              <textarea id={id} rows={4} value={value} onChange={(e) => set(e.target.value)} disabled={readOnly} />
            ) : field.type === "select" ? (
              <select id={id} value={value} onChange={(e) => set(e.target.value)} disabled={readOnly}>
                <option value="">Select…</option>
                {field.options.map((option) => (
                  <option key={option} value={option}>{option}</option>
                ))}
              </select>
            ) : field.type === "list" ? (
              <textarea
                id={id}
                rows={3}
                value={value}
                placeholder="One item per line"
                onChange={(e) => set(e.target.value)}
                disabled={readOnly}
              />
            ) : (
              <input
                id={id}
                type={field.type === "number" ? "number" : "text"}
                value={value}
                onChange={(e) => set(e.target.value)}
                disabled={readOnly}
              />
            )}
            {field.help && <small>{field.help}</small>}
            {fieldErrors[field.key] && <small className="cf-field-error">{fieldErrors[field.key]}</small>}
          </div>
        );
      })}

      {!readOnly && (
        <div className="cf-brief-field">
          <label htmlFor="brief-notes">Revision note (optional)</label>
          <input id="brief-notes" value={notes} maxLength={2000} onChange={(e) => setNotes(e.target.value)} />
        </div>
      )}

      {error && <div className="cf-stage-error">{error}</div>}
      {savedMessage && <div className="cf-success">{savedMessage}</div>}

      <div className="cf-form-actions">
        <button type="button" className="cf-cancel-button" onClick={showHistory} disabled={brief.version === 0}>
          <History size={15} /> History
        </button>
        {!readOnly && (
          <button type="submit" className="primary-button" disabled={saving}>
            {saving ? <LoaderCircle className="cf-spinner" size={16} /> : <Save size={16} />}
            Save new version
          </button>
        )}
      </div>

      {versions && (
        <ol className="cf-brief-history">
          {versions.map((v) => (
            <li key={v.version}>
              <strong>v{v.version}</strong>
              <span>{new Date(v.created_at).toLocaleString()}</span>
              {v.approved_at && <span className="cf-brief-pill approved">Approved</span>}
              {v.source === "ai" && <span className="cf-brief-pill pending">AI</span>}
              {v.notes && <em>{v.notes}</em>}
            </li>
          ))}
        </ol>
      )}
    </form>
  );
}
