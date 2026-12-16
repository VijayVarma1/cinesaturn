import { useEffect, useMemo, useRef, useState } from "react";
import { ArrowDown, ArrowUp, Check, Clapperboard, Film, LoaderCircle, Play, RefreshCw, Save, ShieldAlert, Trash2, X } from "lucide-react";

import { api, API_URL } from "../api/client";
import FinalRenderPanel from "../components/FinalRenderPanel";
import type { EditingState, Project, TimelineClip, TimelineContent, TimelineView } from "../types";
import { takeRequestedProject } from "../navigation";
import DeleteButton from "../components/DeleteDialog";

type Props = {
  projects: Project[];
  projectsLoading: boolean;
  projectsError: string;
};

const fmtTime = (s: number) => `${Math.floor(s / 60)}:${(s % 60).toFixed(1).padStart(4, "0")}`;
const label = (v: string) => v.replaceAll("_", " ");
const activeRender = (s: EditingState | null) =>
  !!s?.renders.some((r) => r.status === "queued" || r.status === "running" || r.output.review?.status === "running");

function totalDuration(c: TimelineContent) {
  return c.clips.reduce((t, clip, i) => t + clip.duration - (i < c.clips.length - 1 && clip.transition !== "cut" ? clip.transition_duration : 0), 0);
}

export default function EditingStudio({ projects, projectsLoading, projectsError }: Props) {
  const active = useMemo(() => projects.filter((p) => !p.archived_at), [projects]);
  const [projectId, setProjectId] = useState<number | null>(() => takeRequestedProject("editing"));
  const effectiveId = projectId ?? active[0]?.id ?? null;
  const [state, setState] = useState<EditingState | null>(null);
  const [draft, setDraft] = useState<TimelineContent | null>(null);
  const [note, setNote] = useState("");
  const [error, setError] = useState("");
  const [working, setWorking] = useState(false);
  const [ack, setAck] = useState<TimelineView | null>(null);
  const [scene, setScene] = useState<number | "">("");
  const [genFormat, setGenFormat] = useState("");
  const timer = useRef<number | undefined>(undefined);

  function apply(next: EditingState) {
    setState(next);
    setDraft(next.latest ? structuredClone(next.latest.content) : null);
    window.clearTimeout(timer.current);
    if (activeRender(next) && effectiveId !== null) {
      const id = effectiveId;
      timer.current = window.setTimeout(() => {
        api.editingState(id).then(setStateKeepingDraft).catch(() => undefined);
      }, 2000);
    }
  }

  function setStateKeepingDraft(next: EditingState) {
    setState(next);
    window.clearTimeout(timer.current);
    if (activeRender(next) && effectiveId !== null) {
      const id = effectiveId;
      timer.current = window.setTimeout(() => {
        api.editingState(id).then(setStateKeepingDraft).catch(() => undefined);
      }, 2000);
    }
  }

  useEffect(() => {
    if (effectiveId === null) return;
    let cancelled = false;
    const pending = timer;
    api.editingState(effectiveId)
      .then((next) => { if (!cancelled) { apply(next); setError(""); } })
      .catch((err) => { if (!cancelled) setError(err instanceof Error ? err.message : "Unable to load the timeline."); });
    return () => { cancelled = true; window.clearTimeout(pending.current); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [effectiveId]);

  async function act(action: () => Promise<unknown>, keepDraft = false) {
    if (effectiveId === null) return;
    setWorking(true);
    setError("");
    try {
      await action();
      const next = await api.editingState(effectiveId);
      if (keepDraft) setStateKeepingDraft(next); else apply(next);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Action failed.");
    } finally {
      setWorking(false);
    }
  }

  const latest = state?.latest ?? null;
  const dirty = !!latest && !!draft && JSON.stringify(draft) !== JSON.stringify(latest.content);
  const locked = !!state?.locked;
  const editable = !!latest && !locked && !working;
  const rendering = activeRender(state);
  const lastRender = state?.renders.find((r) => r.status === "succeeded");
  const scenes = useMemo(() => [...new Set(latest?.content.clips.map((c) => c.scene) ?? [])], [latest]);

  function updateClip(index: number, patch: Partial<TimelineClip>) {
    setDraft((d) => d && { ...d, clips: d.clips.map((c, i) => (i === index ? { ...c, ...patch } : c)) });
  }

  function move(index: number, delta: number) {
    setDraft((d) => {
      if (!d) return d;
      const clips = [...d.clips];
      const target = index + delta;
      if (target < 0 || target >= clips.length) return d;
      [clips[index], clips[target]] = [clips[target], clips[index]];
      return { ...d, clips };
    });
  }

  async function approve(tl: TimelineView, acknowledge: boolean) {
    await act(() => api.approveTimeline(effectiveId!, tl.id, acknowledge));
    setAck(null);
  }

  return (
    <section className="content">
      <div className="welcome-row">
        <div>
          <div className="eyebrow"><Clapperboard size={15} /> EDITING STUDIO</div>
          <h1>Editing <span>Studio</span></h1>
          <p>Assemble approved storyboard images into a timed edit: order, durations, transitions, motion and format. Every save is a new version.</p>
        </div>
      </div>

      {projectsError ? <div className="cf-alert" role="alert"><span>{projectsError}</span></div>
        : projectsLoading && active.length === 0 ? <div className="cf-empty-state"><LoaderCircle className="cf-spinner" size={25} /></div>
        : active.length === 0 ? <div className="cf-empty-state"><h3>No projects yet</h3></div> : (
        <>
          <div className="cf-toolbar">
            <select value={effectiveId ?? ""} onChange={(e) => { setState(null); setDraft(null); setProjectId(Number(e.target.value)); }}>
              {active.map((p) => <option key={p.id} value={p.id}>{p.title} · {p.workflow_name}</option>)}
            </select>
            {state && (
              <span className={`cf-brief-pill ${state.renderer.available ? "complete" : "pending"}`} title={state.renderer.version ?? state.renderer.detail}>
                FFmpeg {state.renderer.available ? "ready" : "unavailable"}
              </span>
            )}
          </div>
          {error && <div className="cf-alert" role="alert"><span>{error}</span></div>}
          {state && !state.renderer.available && <div className="cf-dir-notice small"><ShieldAlert size={16} /><span>{state.renderer.detail}</span></div>}

          {!state ? <div className="cf-empty-state"><LoaderCircle className="cf-spinner" size={25} /></div>
            : !state.storyboard ? <p className="cf-muted-note">Approve a storyboard and its images first (Storyboard Studio → Image Studio).</p> : (
            <div className="cf-dir-steps">
              <div className="cf-dir-controls">
                <select value={genFormat} onChange={(e) => setGenFormat(e.target.value)} disabled={locked}>
                  <option value="">Brief / workflow default{state.default_format ? ` (${state.default_format})` : ""}</option>
                  {state.formats.map((f) => <option key={f} value={f}>{f}</option>)}
                </select>
                <button className={latest ? "cf-stage-btn" : "primary-button"} disabled={locked || working} data-tutorial="editing-generate"
                  onClick={() => act(() => api.generateTimeline(effectiveId!, genFormat))}>
                  <Film size={15} /> {latest ? "Generate new timeline" : "Generate timeline from storyboard"}
                </button>
                {latest && <button className="cf-stage-btn" disabled={!editable}
                  onClick={() => act(() => api.refreshTimelineMedia(effectiveId!, latest.id))}><RefreshCw size={13} /> Refresh media</button>}
                {locked && <span className="cf-muted">The Editing stage is in review or approved; reopen it to edit.</span>}
              </div>

              {latest && draft && (
                <>
                  <div className="cf-ed-summary">
                    <strong>v{latest.version}</strong>
                    <span className={`cf-brief-pill ${latest.status === "approved" ? "approved" : ""}`}>{latest.status}</span>
                    <span>{draft.clips.length} clips · {fmtTime(totalDuration(draft))}</span>
                    <span>{draft.format} · {draft.framing} · {draft.fps} fps</span>
                    {latest.validation.errors.length > 0 && <span className="cf-err-count">{latest.validation.errors.length} blocking</span>}
                    {latest.validation.warnings.length > 0 && <span className="cf-warn-count">{latest.validation.warnings.length} warnings</span>}
                    {dirty && <span className="cf-warn-count">Unsaved changes</span>}
                  </div>

                  {(latest.validation.errors.length > 0 || latest.validation.warnings.length > 0) && (
                    <ul className="cf-ed-issues">
                      {latest.validation.errors.map((e) => <li key={e} className="cf-stage-error">{e}</li>)}
                      {latest.validation.warnings.map((w) => <li key={w} className="cf-ed-warning">{w}</li>)}
                    </ul>
                  )}

                  <div className="cf-ed-settings">
                    <label>Format
                      <select value={draft.format} disabled={!editable} onChange={(e) => setDraft({ ...draft, format: e.target.value })}>
                        {state.formats.map((f) => <option key={f} value={f}>{f}</option>)}
                      </select>
                    </label>
                    <label>Framing
                      <select value={draft.framing} disabled={!editable} onChange={(e) => setDraft({ ...draft, framing: e.target.value as "fit" | "fill" })}>
                        <option value="fit">Fit (letterbox)</option>
                        <option value="fill">Fill (crop to focus)</option>
                      </select>
                    </label>
                    <label>Frame rate
                      <select value={draft.fps} disabled={!editable} onChange={(e) => setDraft({ ...draft, fps: Number(e.target.value) })}>
                        {state.fps_options.map((f) => <option key={f} value={f}>{f}</option>)}
                      </select>
                    </label>
                    <label className="cf-ed-check"><input type="checkbox" checked={draft.fade_in} disabled={!editable}
                      onChange={(e) => setDraft({ ...draft, fade_in: e.target.checked })} /> Fade in</label>
                    <label className="cf-ed-check"><input type="checkbox" checked={draft.fade_out} disabled={!editable}
                      onChange={(e) => setDraft({ ...draft, fade_out: e.target.checked })} /> Fade out</label>
                    <label>Fade (s)
                      <input type="number" min={0.2} max={3} step={0.1} value={draft.fade_duration} disabled={!editable}
                        onChange={(e) => setDraft({ ...draft, fade_duration: Number(e.target.value) })} />
                    </label>
                  </div>

                  <div className="cf-ed-clips">
                    {draft.clips.map((c, i) => (
                      <div key={c.shot_id} className={`cf-ed-clip ${i > 0 && draft.clips[i - 1].scene !== c.scene ? "scene-start" : ""}`}>
                        <div className="cf-ed-thumb">
                          {c.asset_id ? <img src={`${API_URL}/api/assets/${c.asset_id}/file`} alt={c.shot_id} loading="lazy"
                            style={{ objectPosition: `${c.focus_x * 100}% ${c.focus_y * 100}%` }} className={draft.framing} />
                            : <span className="cf-stage-error">No approved image</span>}
                        </div>
                        <div className="cf-ed-meta">
                          <strong>S{c.scene} · {c.shot_id.replace(/^P\d+-SB\d+-/, "")}</strong>
                          <small>{c.description}</small>
                          {c.disclosure_label && <span className="cf-disclosure"><ShieldAlert size={11} /> {c.disclosure_label}</span>}
                          {c.video_asset_id ? (
                            <label className="cf-ed-video" title="An approved animated clip exists for this shot (Video Studio). Untick to keep the still frame with camera motion.">
                              <input type="checkbox" checked={c.use_video !== false} disabled={!editable}
                                onChange={(e) => updateClip(i, { use_video: e.target.checked })} /> Animated clip
                            </label>
                          ) : null}
                        </div>
                        <div className="cf-ed-fields">
                          <label>Duration
                            <input type="number" min={0.5} max={60} step={0.25} value={c.duration} disabled={!editable}
                              onChange={(e) => updateClip(i, { duration: Number(e.target.value) })} />
                          </label>
                          <label>Motion
                            <select value={c.motion} disabled={!editable} onChange={(e) => updateClip(i, { motion: e.target.value })}>
                              {state.motions.map((m) => <option key={m} value={m}>{label(m)}</option>)}
                            </select>
                          </label>
                          {c.motion !== "static" && (
                            <label>Strength
                              <input type="number" min={0} max={0.4} step={0.02} value={c.motion_strength} disabled={!editable}
                                onChange={(e) => updateClip(i, { motion_strength: Number(e.target.value) })} />
                            </label>
                          )}
                          {draft.framing === "fill" && (
                            <label>Focus
                              <input type="range" min={0} max={1} step={0.05} value={c.focus_x} disabled={!editable}
                                onChange={(e) => updateClip(i, { focus_x: Number(e.target.value) })} />
                            </label>
                          )}
                          {i < draft.clips.length - 1 && (
                            <label>Then
                              <select value={c.transition} disabled={!editable} onChange={(e) => updateClip(i, { transition: e.target.value })}>
                                {state.transitions.map((t) => <option key={t} value={t}>{label(t)}</option>)}
                              </select>
                            </label>
                          )}
                          {i < draft.clips.length - 1 && c.transition !== "cut" && (
                            <label>Over (s)
                              <input type="number" min={0.2} max={3} step={0.05} value={c.transition_duration} disabled={!editable}
                                onChange={(e) => updateClip(i, { transition_duration: Number(e.target.value) })} />
                            </label>
                          )}
                        </div>
                        <div className="cf-ed-order">
                          <button className="icon-button" aria-label="Move up" disabled={!editable || i === 0} onClick={() => move(i, -1)}><ArrowUp size={14} /></button>
                          <button className="icon-button" aria-label="Move down" disabled={!editable || i === draft.clips.length - 1} onClick={() => move(i, 1)}><ArrowDown size={14} /></button>
                          <button className="icon-button" aria-label="Remove from edit" disabled={!editable || draft.clips.length === 1}
                            onClick={() => setDraft({ ...draft, clips: draft.clips.filter((_, k) => k !== i) })}><Trash2 size={14} /></button>
                        </div>
                      </div>
                    ))}
                  </div>

                  <div className="cf-ed-actions">
                    <input className="cf-ed-note" placeholder="What changed? (saved with the version)" value={note} maxLength={1000}
                      disabled={!editable} onChange={(e) => setNote(e.target.value)} />
                    <button className="cf-cancel-button" disabled={!dirty || working} onClick={() => setDraft(structuredClone(latest.content))}>Discard</button>
                    <button className="primary-button" disabled={!dirty || !editable}
                      onClick={() => act(async () => { await api.saveTimeline(effectiveId!, latest.id, draft, note); setNote(""); })}>
                      <Save size={15} /> Save as v{latest.version + 1}
                    </button>
                    <button className="cf-stage-btn primary" disabled={dirty || !editable || latest.status !== "draft" || latest.validation.errors.length > 0}
                      onClick={() => (latest.validation.warnings.length ? setAck(latest) : approve(latest, false))}>
                      <Check size={14} /> Approve timeline
                    </button>
                  </div>

                  <div className="cf-ed-render">
                    <h2>Preview render</h2>
                    <div className="cf-dir-controls">
                      <select value={scene} onChange={(e) => setScene(e.target.value ? Number(e.target.value) : "")}>
                        <option value="">Whole film</option>
                        {scenes.map((s) => <option key={s} value={s}>Scene {s}</option>)}
                      </select>
                      <button className="cf-stage-btn primary" disabled={dirty || working || rendering || !state.renderer.available || latest.validation.errors.length > 0}
                        title={dirty ? "Save your changes first" : undefined}
                        onClick={() => act(() => api.renderTimeline(effectiveId!, latest.id, scene === "" ? null : scene), true)}>
                        <Play size={14} /> Render preview (640 px)
                      </button>
                    </div>
                    {state.renders.filter((r) => r.kind !== "final").slice(0, 5).map((r) => (
                      <div key={r.id} className="cf-ed-job">
                        <span>v{state.history.find((h) => h.id === r.timeline_id)?.version ?? "?"} · {r.scene ? `scene ${r.scene}` : "film"}</span>
                        <span className={`cf-brief-pill ${r.status === "succeeded" ? "approved" : r.status === "failed" ? "pending" : ""}`}>{r.status}</span>
                        {(r.status === "running" || r.status === "queued") && (
                          <>
                            <progress max={1} value={r.progress} />
                            <button className="cf-stage-btn" onClick={() => act(() => api.cancelRender(effectiveId!, r.id), true)}><X size={12} /> Cancel</button>
                          </>
                        )}
                        {r.status === "succeeded" && <small>{r.output.duration?.toFixed(2)} s · {Math.round((r.output.size ?? 0) / 1024)} KB</small>}
                        {r.error && <small className="cf-stage-error">{r.error.slice(0, 240)}</small>}
                        {(r.status === "succeeded" || r.status === "failed" || r.status === "cancelled") && (
                          <DeleteButton items={[{ kind: "render", id: r.id }]} title="Move this preview render to Trash"
                            onDeleted={() => act(async () => undefined, true)} />)}
                      </div>
                    ))}
                    {lastRender && (
                      <video key={lastRender.id} className="cf-ed-player" controls src={`${API_URL}/api/renders/${lastRender.id}/file`} />
                    )}
                  </div>

                  <FinalRenderPanel projectId={effectiveId!} state={state} working={working} act={act} />

                  <details className="cf-ed-history">
                    <summary>Version history ({state.history.length})</summary>
                    <ul>
                      {state.history.map((h) => (
                        <li key={h.id}>
                          <strong>v{h.version}</strong> <span className={`cf-brief-pill ${h.status === "approved" ? "approved" : ""}`}>{h.status}</span>{" "}
                          {h.source} · {h.clips} clips · {fmtTime(h.duration)} · {new Date(h.created_at).toLocaleString()}
                          {h.note && <> — <em>{h.note}</em></>}
                          {h.status !== "approved" && h.id !== latest.id && (
                            <> <DeleteButton items={[{ kind: "timeline", id: h.id }]} title={`Delete timeline v${h.version}`}
                              onDeleted={() => act(async () => undefined, true)} /></>)}
                        </li>
                      ))}
                    </ul>
                  </details>
                </>
              )}
            </div>
          )}
        </>
      )}

      {ack && (
        <div className="cf-modal-backdrop" onMouseDown={() => setAck(null)}>
          <div className="cf-modal" onMouseDown={(e) => e.stopPropagation()} role="dialog" aria-label="Approve with warnings">
            <h2>Approve v{ack.version} with {ack.validation.warnings.length} warning(s)?</h2>
            <ul className="cf-ed-issues">{ack.validation.warnings.map((w) => <li key={w} className="cf-ed-warning">{w}</li>)}</ul>
            <div className="cf-ed-actions">
              <button className="cf-cancel-button" onClick={() => setAck(null)}>Cancel</button>
              <button className="primary-button" disabled={working} onClick={() => approve(ack, true)}>I have reviewed these — approve</button>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
