import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Cpu, Image as ImageIcon, LoaderCircle, RefreshCw, ShieldAlert, Sparkles, X } from "lucide-react";

import { api, API_URL } from "../api/client";
import { ComfyUIStatusBar } from "../components/ComfyUIStatus";
import ImageVariantCard from "../components/ImageVariantCard";
import ShotGenerationSettings from "../components/ShotGenerationSettings";
import type { ImageModel, ImageProfile, ImageState, Project } from "../types";
import { takeRequestedProject } from "../navigation";

type Props = {
  projects: Project[];
  projectsLoading: boolean;
  projectsError: string;
  onOpenProject: (project: Project) => void;
};

const busy = (s: ImageState | null) => !!s && (s.active_jobs ?? 0) > 0;
// polling also waits for consistency checks (they do not block image generation buttons)
const watching = (s: ImageState | null) => busy(s) || (s?.consistency_running ?? 0) > 0;

function poll(id: number, timer: { current: number | undefined }, onState: (s: ImageState) => void, onError: (m: string) => void) {
  window.clearTimeout(timer.current);
  timer.current = window.setTimeout(async () => {
    try {
      const next = await api.imageState(id);
      onState(next);
      if (watching(next)) poll(id, timer, onState, onError);
    } catch (err) {
      onError(err instanceof Error ? err.message : "Lost connection to the backend.");
    }
  }, 3000);
}

export default function ImageStudio({ projects, projectsLoading, projectsError, onOpenProject }: Props) {
  const active = useMemo(() => projects.filter((p) => !p.archived_at), [projects]);
  const [projectId, setProjectId] = useState<number | null>(() => takeRequestedProject("images"));
  const effectiveId = projectId ?? active[0]?.id ?? null;
  const project = active.find((p) => p.id === effectiveId) ?? null;
  const [state, setState] = useState<ImageState | null>(null);
  const [error, setError] = useState("");
  const [working, setWorking] = useState(false);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [enlarged, setEnlarged] = useState<number | null>(null);
  const [compare, setCompare] = useState<number[]>([]);
  const [profiles, setProfiles] = useState<ImageProfile[]>([]);
  const [models, setModels] = useState<ImageModel[]>([]);
  const [modelError, setModelError] = useState("");

  const loadModels = useCallback(async (refresh: boolean) => {
    try {
      // opening or refreshing the selector rescans the folders and tests never-validated compatible models
      const r = await api.imageModels?.(refresh, true);
      if (r && Array.isArray(r.models)) setModels(r.models);
      setModelError("");
    } catch (err) {
      setModelError(err instanceof Error ? err.message : "Unable to list image models.");
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    Promise.resolve(api.imageModels?.(true, true))
      .then((r) => { if (!cancelled && r && Array.isArray(r.models)) setModels(r.models); })
      .catch((err) => { if (!cancelled) setModelError(err instanceof Error ? err.message : "Unable to list image models."); });
    return () => { cancelled = true; };
  }, []);
  useEffect(() => {   // follow model validations started by the scan
    if (!models.some((m) => m.status === "validating")) return;
    const t = window.setTimeout(() => { void loadModels(false); }, 5000);
    return () => window.clearTimeout(t);
  }, [models, loadModels]);

  useEffect(() => {
    let cancelled = false;
    Promise.resolve(api.imageProfiles?.())
      .then((list) => { if (!cancelled && Array.isArray(list)) setProfiles(list); })
      .catch(() => undefined);
    return () => { cancelled = true; };
  }, []);
  const timer = useRef<number | undefined>(undefined);

  const refresh = useCallback(async (id: number) => {
    const next = await api.imageState(id);
    setState(next);
    if (watching(next)) poll(id, timer, setState, setError);
  }, []);

  useEffect(() => {
    if (effectiveId === null) return;
    let cancelled = false;
    const pending = timer;
    api.imageState(effectiveId)
      .then((next) => {
        if (cancelled) return;
        setState(next);
        setError("");
        if (watching(next)) poll(effectiveId, timer, setState, setError);
      })
      .catch((err) => { if (!cancelled) setError(err instanceof Error ? err.message : "Unable to load images."); });
    return () => { cancelled = true; window.clearTimeout(pending.current); };
  }, [effectiveId]);

  async function act(action: () => Promise<unknown>) {
    if (effectiveId === null) return;
    setWorking(true);
    setError("");
    try {
      await action();
      await refresh(effectiveId);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Action failed.");
    } finally {
      setWorking(false);
    }
  }

  const running = busy(state);
  const comfyOnline = state?.comfyui.status === "online";
  const canGenerate = !!state?.storyboard && comfyOnline && !running && !state.locked && state.gpu.state !== "recovery_required";
  const isCard = (s: { shot: { shot_type: string } }) => s.shot.shot_type === "text_card";
  const missing = state?.shots.filter((s) => !isCard(s) && !s.assets.some((a) => a.status !== "rejected")).length ?? 0;
  const cardShots = state?.shots.filter(isCard).length ?? 0;

  return (
    <section className="content">
      <div className="welcome-row">
        <div>
          <div className="eyebrow"><ImageIcon size={15} /> IMAGE STUDIO</div>
          <h1>Image <span>Studio</span></h1>
          <p>Generate one frame per approved shot with the local image engine. Review, compare variants and approve.</p>
        </div>
      </div>

      {projectsError ? <div className="cf-alert" role="alert"><span>{projectsError}</span></div>
        : projectsLoading && active.length === 0 ? <div className="cf-empty-state"><LoaderCircle className="cf-spinner" size={25} /></div>
        : active.length === 0 ? <div className="cf-empty-state"><h3>No projects yet</h3></div> : (
        <>
          <div className="cf-toolbar">
            <select value={effectiveId ?? ""} onChange={(e) => { setState(null); setSelected(new Set()); setProjectId(Number(e.target.value)); }}>
              {active.map((p) => <option key={p.id} value={p.id}>{p.title} · {p.workflow_name}</option>)}
            </select>
            {project && <button className="text-button" onClick={() => onOpenProject(project)}>Open project</button>}
            {effectiveId !== null && <button className="text-button" onClick={() => act(() => Promise.resolve())}>Refresh <RefreshCw size={14} /></button>}
          </div>
          {error && <div className="cf-alert" role="alert"><span>{error}</span></div>}

          {!state ? <div className="cf-empty-state"><LoaderCircle className="cf-spinner" size={25} /></div> : (
            <div className="cf-dir-steps">
              <ComfyUIStatusBar onOnline={() => { if (effectiveId !== null) void refresh(effectiveId); }} />
              <div className="cf-img-status">
                <span className={`cf-brief-pill ${state.gpu.state === "recovery_required" ? "pending" : ""}`}>
                  <Cpu size={12} /> GPU: {state.gpu.state.replace("_", " ")}
                </span>
                {state.storyboard && <span>{state.approved_count}/{state.shots.length} shots approved · {state.image_count} images</span>}
                {state.storyboard && state.approved_usable_count !== undefined && state.approved_usable_count < (state.approved_count ?? 0) && (
                  <span className="cf-err-count">{(state.approved_count ?? 0) - state.approved_usable_count} approved image(s) failed the technical check and do not count — regenerate them</span>
                )}
              </div>
              {modelError && <div className="cf-dir-notice small warn"><ShieldAlert size={16} /><span>{modelError}</span></div>}
              {state.gpu.state === "recovery_required" && (
                <div className="cf-dir-notice small warn"><ShieldAlert size={16} />
                  <span>{state.gpu.detail} Use Settings → GPU → Recover once the cause is resolved.</span></div>
              )}
              {!state.storyboard ? (
                <p className="cf-muted-note">Approve a storyboard in Storyboard Studio first.</p>
              ) : (
                <>
                  <div className="cf-dir-controls">
                    <button className="primary-button" disabled={!canGenerate || working || missing === 0} data-tutorial="image-generate"
                      onClick={() => act(() => api.generateImages(effectiveId!, "missing"))}>
                      <Sparkles size={16} /> Generate {missing} missing
                    </button>
                    <button className="cf-stage-btn" disabled={!canGenerate || working || selected.size === 0}
                      onClick={() => act(async () => { await api.generateImages(effectiveId!, "selected", [...selected]); setSelected(new Set()); })}>
                      New variant for {selected.size} selected
                    </button>
                    <button className="cf-stage-btn" disabled={working} title="Look for new or changed image models in the ComfyUI model folders"
                      onClick={() => act(() => loadModels(true))}>
                      <RefreshCw size={13} /> Refresh models
                    </button>
                    {cardShots > 0 && (
                      <button className="cf-stage-btn" disabled={!state.storyboard || working || state.locked}
                        title="Draws each text-card shot legibly at its native frame size, with the storyboard's exact words. Cards are candidates to review like any image."
                        onClick={() => act(() => api.renderTextCards(effectiveId!))}>
                        Render {cardShots} text card(s)
                      </button>
                    )}
                    <button className="cf-stage-btn" disabled={working || running || (state.consistency_running ?? 0) > 0}
                      title="Compares each shot with the reference images of the identities it shows, using the local vision model. Advisory only: nothing is approved or rejected."
                      onClick={() => act(() => api.checkConsistency(effectiveId!))}>
                      Check consistency
                    </button>
                    {running && <span className="cf-muted"><LoaderCircle className="cf-spinner" size={14} /> Generating {state.active_jobs} image(s)…</span>}
                    {(state.consistency_running ?? 0) > 0 && <span className="cf-muted"><LoaderCircle className="cf-spinner" size={14} /> Checking consistency ({state.consistency_running})…</span>}
                  </div>

                  <div className="cf-img-grid">
                    {state.shots.map((shot) => (
                      <article key={shot.shot_id} className={`cf-img-shot ${shot.approved_asset_id ? "approved" : ""}`}>
                        <header>
                          <label>
                            <input type="checkbox" checked={selected.has(shot.shot_id)} disabled={!canGenerate}
                              onChange={(e) => setSelected((prev) => {
                                const next = new Set(prev);
                                if (e.target.checked) next.add(shot.shot_id); else next.delete(shot.shot_id);
                                return next;
                              })} />
                            <strong>S{shot.scene} · {shot.shot.shot_type.replaceAll("_", " ")}</strong>
                          </label>
                          <small>{shot.shot_id}</small>
                        </header>
                        <p className="cf-muted">{shot.shot.description}</p>
                        <ShotGenerationSettings shot={shot} models={models} profiles={profiles}
                          disabled={!canGenerate || working}
                          onChange={(body) => act(() => api.setShotImageSettings(effectiveId!, shot.shot_id, body))}
                          onGenerate={() => act(() => api.generateImages(effectiveId!, "selected", [shot.shot_id]))} />
                        {shot.disclosure_label && <div className="cf-disclosure"><ShieldAlert size={12} /> {shot.disclosure_label}</div>}
                        {shot.job && shot.job.status === "failed" && !shot.assets.length && <div className="cf-stage-error">{shot.job.error}</div>}
                        {shot.job && ["queued", "running"].includes(shot.job.status) && (
                          <div className="cf-dir-job"><LoaderCircle className="cf-spinner" size={14} /> {shot.job.status === "queued" ? "Queued" : "Generating"}…</div>
                        )}
                        <div className="cf-variants">
                          {shot.assets.map((a) => (
                            <ImageVariantCard key={a.id} asset={a} locked={state.locked} working={working}
                              models={models} profiles={profiles}
                              compareSelected={compare.includes(a.id)}
                              onEnlarge={setEnlarged}
                              onReview={(decision, ack) => act(() => ack ? api.reviewAsset(a.id, decision, "", true) : api.reviewAsset(a.id, decision))}
                              onRegenerate={(reason, identity, model, prof) => act(() => api.regenerateAsset(a.id, reason, identity, model, prof))}
                              onToggleCompare={() => setCompare((prev) => prev.includes(a.id) ? prev.filter((x) => x !== a.id) : [...prev, a.id].slice(-2))}
                              onDeleted={() => void act(async () => undefined)} />
                          ))}
                        </div>
                      </article>
                    ))}
                  </div>
                </>
              )}
            </div>
          )}
        </>
      )}

      {compare.length === 2 && (
        <div className="cf-modal-backdrop" onMouseDown={() => setCompare([])}>
          <div className="cf-img-compare" role="dialog" aria-label="Compare versions" onMouseDown={(e) => e.stopPropagation()}>
            {compare.map((id) => {
              const a = state?.shots.flatMap((s) => s.assets).find((x) => x.id === id);
              return (
                <figure key={id}>
                  <img src={`${API_URL}/api/assets/${id}/file`} alt={`Version ${a?.variant ?? ""}`} />
                  <figcaption>
                    <strong>{a?.model_name ?? "model not recorded"}</strong> · {a?.shot_id} · v{a?.variant} · seed {a?.seed}
                    {" "}· {a?.width}×{a?.height} · {String((a?.generation as { settings?: { quality_profile?: string } })?.settings?.quality_profile ?? "gpu_production").replace("_", " ")}
                    {" "}· {(a?.generation as { duration_ms?: number })?.duration_ms ? `${(((a?.generation as { duration_ms?: number }).duration_ms ?? 0) / 1000).toFixed(1)} s` : "time —"}
                    {" "}· technical {a?.review?.technical?.status ?? "not checked"} · {a?.status}
                  </figcaption>
                </figure>
              );
            })}
            <button className="cf-stage-btn" onClick={() => setCompare([])}><X size={12} /> Close</button>
          </div>
        </div>
      )}
      {enlarged !== null && (
        <div className="cf-modal-backdrop" onMouseDown={() => setEnlarged(null)}>
          <img className="cf-enlarged" src={`${API_URL}/api/assets/${enlarged}/file`} alt="Enlarged frame" />
        </div>
      )}
    </section>
  );
}
