import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Check, Clapperboard, Cpu, LoaderCircle, Mic, RefreshCw, ShieldAlert, Sparkles, X } from "lucide-react";

import { api, API_URL } from "../api/client";
import type { Project, VideoShot, VideoState } from "../types";

type Props = {
  projects: Project[];
  projectsLoading: boolean;
  projectsError: string;
  onOpenProject: (project: Project) => void;
};

const busy = (s: VideoState | null) => !!s && (s.active_jobs ?? 0) > 0;

function poll(id: number, timer: { current: number | undefined }, onState: (s: VideoState) => void, onError: (m: string) => void) {
  window.clearTimeout(timer.current);
  timer.current = window.setTimeout(async () => {
    try {
      const next = await api.videoState(id);
      onState(next);
      if (busy(next)) poll(id, timer, onState, onError);
    } catch (err) {
      onError(err instanceof Error ? err.message : "Lost connection to the backend.");
    }
  }, 5000);
}

export default function VideoStudio({ projects, projectsLoading, projectsError, onOpenProject }: Props) {
  const active = useMemo(() => projects.filter((p) => !p.archived_at), [projects]);
  const [projectId, setProjectId] = useState<number | null>(null);
  const effectiveId = projectId ?? active[0]?.id ?? null;
  const project = active.find((p) => p.id === effectiveId) ?? null;
  const [state, setState] = useState<VideoState | null>(null);
  const [error, setError] = useState("");
  const [working, setWorking] = useState(false);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [prompts, setPrompts] = useState<Record<string, string>>({});
  const [lines, setLines] = useState<Record<string, number>>({});
  const timer = useRef<number | undefined>(undefined);

  const refresh = useCallback(async (id: number) => {
    const next = await api.videoState(id);
    setState(next);
    if (busy(next)) poll(id, timer, setState, setError);
  }, []);

  useEffect(() => {
    if (effectiveId === null) return;
    let cancelled = false;
    const pending = timer;
    api.videoState(effectiveId)
      .then((next) => {
        if (cancelled) return;
        setState(next);
        setError("");
        if (busy(next)) poll(effectiveId, timer, setState, setError);
      })
      .catch((err) => { if (!cancelled) setError(err instanceof Error ? err.message : "Unable to load clips."); });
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
  const movementBlocked = state?.unavailable.movement ?? null;
  const lipsyncBlocked = state?.unavailable.lipsync ?? null;
  const canWork = !!state?.storyboard && !running && !state.locked && state.gpu.state !== "recovery_required";
  const animatable = (s: VideoShot) => s.shot_type !== "text_card" && s.image_asset_id !== null;
  const missing = state?.shots.filter((s) => animatable(s) && !s.clips.some((c) => c.status !== "rejected")).length ?? 0;
  const edited = (ids: string[]) => Object.fromEntries(ids.filter((id) => prompts[id]?.trim()).map((id) => [id, prompts[id].trim()]));
  const linesFor = (shot: VideoShot) => {
    const all = state?.lines ?? [];
    return [...all.filter((l) => l.scene === shot.scene), ...all.filter((l) => l.scene !== shot.scene)];
  };

  return (
    <section className="content">
      <div className="welcome-row">
        <div>
          <div className="eyebrow"><Clapperboard size={15} /> VIDEO STUDIO</div>
          <h1>Video <span>Studio</span></h1>
          <p>Bring approved frames to life with the local video engine: movement for any shot, lip sync for a spoken line.
            Review each clip; the edit uses approved clips and keeps the still frame everywhere else.</p>
        </div>
      </div>

      {projectsError ? <div className="cf-alert" role="alert"><span>{projectsError}</span></div>
        : projectsLoading && active.length === 0 ? <div className="cf-empty-state"><LoaderCircle className="cf-spinner" size={25} /></div>
        : active.length === 0 ? <div className="cf-empty-state"><h3>No projects yet</h3></div> : (
        <>
          <div className="cf-toolbar">
            <select aria-label="Project" value={effectiveId ?? ""}
              onChange={(e) => { setState(null); setSelected(new Set()); setPrompts({}); setProjectId(Number(e.target.value)); }}>
              {active.map((p) => <option key={p.id} value={p.id}>{p.title} · {p.workflow_name}</option>)}
            </select>
            {project && <button className="text-button" onClick={() => onOpenProject(project)}>Open project</button>}
            {effectiveId !== null && <button className="text-button" onClick={() => act(() => Promise.resolve())}>Refresh <RefreshCw size={14} /></button>}
          </div>
          {error && <div className="cf-alert" role="alert"><span>{error}</span></div>}

          {!state ? <div className="cf-empty-state"><LoaderCircle className="cf-spinner" size={25} /></div> : (
            <div className="cf-dir-steps">
              <div className="cf-img-status">
                <span className={`cf-brief-pill ${state.comfyui.status === "online" ? "complete" : "pending"}`}>
                  ComfyUI {state.comfyui.status === "online" ? `online · ${state.comfyui.version ?? ""}` : "offline"}
                </span>
                <span className={`cf-brief-pill ${state.gpu.state === "recovery_required" ? "pending" : ""}`}>
                  <Cpu size={12} /> GPU: {state.gpu.state.replace("_", " ")}
                </span>
                {state.storyboard && <span>{state.approved_count}/{state.shots.filter(animatable).length} shots with an approved clip · {state.clip_count} clips</span>}
              </div>
              {movementBlocked && (
                <div className="cf-dir-notice small" role="status"><ShieldAlert size={16} />
                  <span>Animated video is not available: {movementBlocked}</span></div>
              )}
              {!movementBlocked && (
                <div className="cf-dir-notice small"><Sparkles size={16} />
                  <span>Each clip takes several minutes on the GPU (about 5–11 min on an RTX 3060). Text and image work wait
                    while clips are made. Queue a batch and come back later.</span></div>
              )}
              {!state.storyboard ? (
                <p className="cf-muted-note">{state.message ?? "Approve a storyboard and its images first."}</p>
              ) : (
                <>
                  <div className="cf-dir-controls">
                    <button className="primary-button" disabled={!canWork || working || missing === 0 || !!movementBlocked}
                      onClick={() => act(() => api.generateClips(effectiveId!, "missing", undefined,
                        edited(state.shots.map((s) => s.shot_id))))}>
                      <Sparkles size={16} /> Animate {missing} shot(s)
                    </button>
                    <button className="cf-stage-btn" disabled={!canWork || working || selected.size === 0 || !!movementBlocked}
                      onClick={() => act(async () => {
                        await api.generateClips(effectiveId!, "selected", [...selected], edited([...selected]));
                        setSelected(new Set());
                      })}>
                      New clip for {selected.size} selected
                    </button>
                    {running && <span className="cf-muted"><LoaderCircle className="cf-spinner" size={14} /> Making {state.active_jobs} clip(s)…</span>}
                  </div>

                  <div className="cf-img-grid">
                    {state.shots.map((shot) => (
                      <article key={shot.shot_id} className={`cf-img-shot ${shot.approved_clip_id ? "approved" : ""}`}>
                        <header>
                          <label>
                            <input type="checkbox" checked={selected.has(shot.shot_id)} disabled={!canWork || !animatable(shot)}
                              aria-label={`Select ${shot.shot_id}`}
                              onChange={(e) => setSelected((prev) => {
                                const next = new Set(prev);
                                if (e.target.checked) next.add(shot.shot_id); else next.delete(shot.shot_id);
                                return next;
                              })} />
                            <strong>S{shot.scene} · {shot.shot_type.replaceAll("_", " ")}</strong>
                          </label>
                          <small>{shot.shot_id} · {shot.duration ?? "?"} s</small>
                        </header>
                        {shot.image_asset_id !== null
                          ? <img className="cf-video-frame" src={`${API_URL}/api/assets/${shot.image_asset_id}/file`} alt={`${shot.shot_id} approved frame`} loading="lazy" />
                          : <p className="cf-muted">{shot.shot_type === "text_card" ? "Text card: stays still." : "No approved image yet (Image Studio)."}</p>}
                        {animatable(shot) && (
                          <>
                            <label className="cf-video-prompt">
                              <span>Motion</span>
                              <textarea rows={3} value={prompts[shot.shot_id] ?? shot.motion_prompt} disabled={!canWork}
                                onChange={(e) => setPrompts((p) => ({ ...p, [shot.shot_id]: e.target.value }))} />
                            </label>
                            {(state.lines.length > 0) && (
                              <div className="cf-video-lipsync">
                                <select aria-label={`Line for ${shot.shot_id}`} value={lines[shot.shot_id] ?? ""} disabled={!canWork || !!lipsyncBlocked}
                                  onChange={(e) => setLines((l) => ({ ...l, [shot.shot_id]: Number(e.target.value) }))}>
                                  <option value="">Lip sync: choose a line…</option>
                                  {linesFor(shot).map((l) => (
                                    <option key={l.asset_id} value={l.asset_id}>
                                      S{l.scene ?? "?"} · {l.speaker}: {(l.text ?? "").slice(0, 60)} ({l.duration?.toFixed(1)} s)
                                    </option>
                                  ))}
                                </select>
                                <button className="cf-stage-btn" disabled={!canWork || working || !lines[shot.shot_id] || !!lipsyncBlocked}
                                  title={lipsyncBlocked ?? "The person in this frame speaks the chosen line."}
                                  onClick={() => act(() => api.lipSync(effectiveId!, shot.shot_id, lines[shot.shot_id]))}>
                                  <Mic size={12} /> Lip sync
                                </button>
                              </div>
                            )}
                          </>
                        )}
                        {shot.job && shot.job.status === "failed" && <div className="cf-stage-error">{shot.job.error}</div>}
                        {shot.job && ["queued", "running"].includes(shot.job.status) && (
                          <div className="cf-dir-job"><LoaderCircle className="cf-spinner" size={14} />
                            {shot.job.status === "queued" ? " Queued" : " Generating"} {shot.job.mode === "lipsync" ? "lip-sync" : "movement"} clip…</div>
                        )}
                        <div className="cf-variants">
                          {shot.clips.map((c) => (
                            <figure key={c.id} className={`cf-variant ${c.status}`}>
                              <video src={`${API_URL}/api/assets/${c.id}/file`} controls preload="metadata" loop muted={c.mode !== "lipsync"}
                                aria-label={`${shot.shot_id} clip ${c.variant}`} />
                              <figcaption>
                                <span>{c.mode === "lipsync" ? "lip sync" : "movement"} · v{c.variant} · {c.seconds?.toFixed(1)} s · {c.minutes} min</span>
                                <span className={`cf-brief-pill ${c.status === "approved" ? "approved" : c.status === "rejected" ? "pending" : ""}`}>{c.status}</span>
                              </figcaption>
                              {c.speech && <small className="cf-muted">“{c.speech.text}” — {c.speech.speaker}</small>}
                              {c.shortened && <small className="cf-muted">Shorter than the {c.mode === "lipsync" ? "line" : "shot"}: the edit holds its last frame.</small>}
                              {!state.locked && (
                                <div className="cf-variant-actions">
                                  {c.status !== "approved" && <button className="cf-stage-btn primary" disabled={working}
                                    onClick={() => act(() => api.reviewAsset(c.id, "approve"))}><Check size={12} /> Approve</button>}
                                  {c.status !== "rejected" && <button className="cf-stage-btn" disabled={working}
                                    onClick={() => act(() => api.reviewAsset(c.id, "reject"))}><X size={12} /> Reject</button>}
                                </div>
                              )}
                            </figure>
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
    </section>
  );
}
