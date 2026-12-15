import { useCallback, useEffect, useState } from "react";
import { CheckCircle2, ChevronDown, ChevronUp, Layers, LoaderCircle, RefreshCw, ShieldCheck, Star } from "lucide-react";

import { api } from "../api/client";
import type { ImageModel } from "../types";

const GB = 1024 ** 3;

function modelStatusClass(m: Pick<ImageModel, "status">): string {
  if (m.status === "ready") return "ok";
  if (m.status === "validating" || m.status === "available") return "pending";
  return "bad";
}

/** Settings → Image engine → Image models: everything the registry discovered in the ComfyUI model folders. */
export default function ImageModelsPanel() {
  const [models, setModels] = useState<ImageModel[] | null>(null);
  const [folders, setFolders] = useState<string[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [open, setOpen] = useState<string | null>(null);

  const load = useCallback(async (refresh: boolean) => {
    setError("");
    try {
      const r = await api.imageModels(refresh, false);
      setModels(r.models);
      setFolders(r.folders ?? []);
      return r.models;
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to list image models.");
      return null;
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    api.imageModels(true, false)
      .then((r) => { if (!cancelled) { setModels(r.models); setFolders(r.folders ?? []); } })
      .catch((err) => { if (!cancelled) setError(err instanceof Error ? err.message : "Unable to list image models."); });
    return () => { cancelled = true; };
  }, []);

  useEffect(() => {   // follow a running validation
    if (!models?.some((m) => m.status === "validating")) return;
    const t = window.setTimeout(() => { void load(true); }, 4000);
    return () => window.clearTimeout(t);
  }, [models, load]);

  async function act(fn: () => Promise<unknown>) {
    setBusy(true);
    setError("");
    try {
      await fn();
      await load(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Action failed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="cf-au-panel" data-testid="image-models-panel" data-tutorial="settings-image-models">
      <h2><Layers size={16} /> Image models</h2>
      <p className="cf-muted">
        Found automatically in ComfyUI's checkpoint folders{folders.length ? <> (<code>{folders.join("; ")}</code>)</> : null}.
        Put a compatible SDXL checkpoint there and press Refresh; it becomes selectable after Validate has run a real
        test image on the GPU. Nothing is downloaded or deleted from here.
      </p>
      <div className="cf-dir-controls">
        <button className="cf-stage-btn" disabled={busy} onClick={() => act(() => api.rescanImageModels())}>
          {busy ? <LoaderCircle className="cf-spinner" size={13} /> : <RefreshCw size={13} />} Refresh models
        </button>
      </div>
      {error && <div className="cf-alert" role="alert"><span>{error}</span></div>}
      {!models ? <LoaderCircle className="cf-spinner" size={18} /> : models.length === 0 ? (
        <p className="cf-muted-note">No image models found in the model folders.</p>
      ) : (
        <div className="cf-img-models">
          {models.map((m) => (
            <div key={m.key} className="cf-img-model" data-testid={`model-${m.file_name}`}>
              <div className="cf-img-model-head">
                <strong>{m.display_name}</strong>
                {m.default && <span className="cf-brief-pill approved"><Star size={11} /> Default</span>}
                <span className={`cf-img-model-status ${modelStatusClass(m)}`}>
                  {m.status === "validating" && <LoaderCircle className="cf-spinner" size={11} />} {m.status_label}
                </span>
              </div>
              <small className="cf-muted">
                {m.family} · version {m.version} · {m.file_bytes ? `${(m.file_bytes / GB).toFixed(2)} GB` : "size unknown"} · {m.file_name}
              </small>
              <small className={m.status === "ready" ? "cf-muted" : "cf-err-count"}>{m.detail}</small>
              <div className="cf-variant-actions wrap">
                {!["unsupported_architecture", "incompatible_configuration", "missing_dependencies", "missing"].includes(m.status) && (
                  <button className="cf-stage-btn" disabled={busy || m.status === "validating"}
                    onClick={() => act(() => api.validateImageModel(m.key))}>
                    <ShieldCheck size={12} /> {m.validation ? "Validate again" : "Validate"}
                  </button>
                )}
                {!m.default && (
                  <button className="cf-stage-btn" disabled={busy || !m.selectable}
                    title={m.selectable ? "New shots without their own choice use this model" : "Only a validated (Ready) model can be the default"}
                    onClick={() => act(() => api.setDefaultImageModel(m.key))}>
                    <CheckCircle2 size={12} /> Set as default
                  </button>
                )}
                <button className="cf-stage-btn" onClick={() => setOpen(open === m.key ? null : m.key)} aria-expanded={open === m.key}>
                  {open === m.key ? <ChevronUp size={12} /> : <ChevronDown size={12} />} Details
                </button>
              </div>
              {open === m.key && (
                <dl className="cf-img-model-details">
                  <dt>Location</dt><dd><code>{m.path}</code></dd>
                  <dt>SHA-256</dt><dd>{m.sha256 ?? "not computed yet (computed by Validate)"}
                    {m.checksum_matches === true && " · matches the published checksum"}
                    {m.checksum_matches === false && " · DOES NOT match the published checksum"}</dd>
                  <dt>Licence</dt><dd>{m.licence}</dd>
                  <dt>Source</dt><dd>{m.source}</dd>
                  <dt>Settings</dt><dd>{m.settings.steps ?? "?"} steps · CFG {m.settings.cfg ?? "?"} · {m.settings.sampler ?? "?"} {m.settings.scheduler ?? ""} — {m.settings_source}</dd>
                  <dt>Resolution</dt><dd>{m.recommended_resolution}</dd>
                  <dt>References</dt><dd>{m.reference_conditioning}</dd>
                  <dt>VRAM</dt><dd>{m.vram}</dd>
                  <dt>Dependencies</dt><dd>{m.dependencies.length ? m.dependencies.map((d) => (
                    <div key={`${d.kind}-${d.name}`} className={d.found ? "" : "cf-err-count"}>{d.found ? "✓" : "✗"} {d.kind}: {d.name}</div>
                  )) : "—"}</dd>
                  <dt>Validation</dt><dd>{m.validation ? (m.validation.ok
                    ? `Passed ${m.validation.at} (test image ${m.validation.plain_seconds ?? "?"} s, with reference ${m.validation.reference_seconds ?? "?"} s)`
                    : `Failed ${m.validation.at}: ${m.validation.error ?? ""}`) : "Not run yet"}</dd>
                  {m.notes && <><dt>Notes</dt><dd>{m.notes}</dd></>}
                </dl>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
