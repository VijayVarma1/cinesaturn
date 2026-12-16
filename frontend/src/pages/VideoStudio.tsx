import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Check, Clapperboard, Cpu, Eye, LoaderCircle, Mic, RefreshCw, ShieldAlert, Sparkles, X } from "lucide-react";

import { api, API_URL } from "../api/client";
import { ComfyUIStatusBar } from "../components/ComfyUIStatus";
import type { DialogueCoverage, Project, VideoClip, VideoShot, VideoState } from "../types";
import { takeRequestedProject } from "../navigation";
import DeleteButton from "../components/DeleteDialog";

type Props = {
  projects: Project[];
  projectsLoading: boolean;
  projectsError: string;
  onOpenProject: (project: Project) => void;
};

const busy = (s: VideoState | null) => !!s && (s.active_jobs ?? 0) > 0;

const LIPSYNC_TEXT: Record<string, string> = {
  approved: "lip-synced", candidate: "clip to review", queued: "queued", running: "being made",
  failed: "FAILED — review", rejected: "clip rejected", missing: "no clip yet", stale: "speaks an older take",
  wrong_clip: "movement clip approved on a speaking shot", not_needed: "voice-over",
};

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

function ClipCard({ clip, shot, locked, working, act }: {
  clip: VideoClip; shot: VideoShot; locked: boolean; working: boolean; act: (a: () => Promise<unknown>) => void;
}) {
  const flags = clip.qa?.flags ?? [];
  const unchecked = !clip.qa || clip.qa.status !== "checked";
  const contested = clip.qa?.contested ?? [];
  const needsWatching = flags.length > 0 || contested.length > 0 || unchecked;
  return (
    <figure className={`cf-variant ${clip.status}`}>
      <video src={`${API_URL}/api/assets/${clip.id}/file`} controls preload="metadata" loop muted={clip.mode !== "lipsync"}
        aria-label={`${shot.shot_id} clip ${clip.variant}`} />
      <figcaption>
        <span>{clip.mode === "lipsync" ? "lip sync" : "movement"} · v{clip.variant} · {clip.seconds?.toFixed(1)} s · {clip.minutes} min</span>
        <span className={`cf-brief-pill ${clip.status === "approved" ? "approved" : clip.status === "rejected" ? "pending" : ""}`}>{clip.status}</span>
      </figcaption>
      {clip.speech_lines && clip.speech_lines.length > 0
        ? clip.speech_lines.map((l) => <small key={l.line_key} className="cf-muted">“{l.text}”</small>)
        : clip.speech && <small className="cf-muted">“{clip.speech.text}” — {clip.speech.speaker}</small>}
      {clip.qa?.status === "checked" && flags.length === 0 && contested.length === 0 && (
        <small className="cf-video-qa ok">Checked{clip.qa.samples ? ` (${clip.qa.samples.length} frames${clip.qa.reviewers?.includes("embedding") ? ", two reviewers" : ""})` : ""}: same people throughout, nobody new.</small>
      )}
      {flags.map((f) => <div key={f} className="cf-err-count">Check found: {f}</div>)}
      {contested.map((f) => <div key={f} className="cf-err-count">Reviewers disagree: {f}. Watch it.</div>)}
      {(clip.qa?.notes ?? []).map((n) => <small key={n} className="cf-muted">Note: {n}</small>)}
      {unchecked && <small className="cf-muted">{clip.qa?.detail ? `Not checked: ${clip.qa.detail}` : "Automatic check pending."}</small>}
      {clip.review_note && <small className="cf-muted">{clip.review_note}</small>}
      {!locked && (
        <div className="cf-variant-actions">
          {clip.status !== "approved" && !needsWatching && <button className="cf-stage-btn primary" disabled={working}
            onClick={() => act(() => api.reviewAsset(clip.id, "approve"))}><Check size={12} /> Approve</button>}
          {clip.status !== "approved" && needsWatching && <button className="cf-stage-btn primary" disabled={working}
            title="You watched this clip and it is right despite the automatic check."
            onClick={() => act(async () => {
              if (clip.status === "rejected") await api.reviewAsset(clip.id, "reset");
              await api.reviewAsset(clip.id, "approve", "Watched despite the automatic check", true);
            })}><Eye size={12} /> I watched it — approve</button>}
          {clip.status !== "rejected" && <button className="cf-stage-btn" disabled={working}
            onClick={() => act(() => api.reviewAsset(clip.id, "reject"))}><X size={12} /> Reject</button>}
          {clip.status !== "approved" && <DeleteButton items={[{ kind: "asset", id: clip.id }]}
            title="Move this clip to Trash" onDeleted={() => act(async () => undefined)} />}
        </div>
      )}
    </figure>
  );
}

function DialoguePanel({ projectId, state, working, act }: {
  projectId: number; state: VideoState; working: boolean; act: (a: () => Promise<unknown>) => void;
}) {
  const [coverage, setCoverage] = useState<DialogueCoverage | null>(null);
  const [error, setError] = useState("");
  const stamp = `${state.clip_count}-${state.approved_count}-${state.active_jobs}`;
  useEffect(() => {
    let cancelled = false;
    api.dialogueCoverage(projectId).then((c) => { if (!cancelled) { setCoverage(c); setError(""); } })
      .catch((err) => { if (!cancelled) setError(err instanceof Error ? err.message : "Unable to load dialogue."); });
    return () => { cancelled = true; };
  }, [projectId, stamp]);
  if (error) return <p className="cf-muted-note">Dialogue coverage: {error}</p>;
  if (!coverage) return null;
  const choose = (key: string, value: string) => act(async () => {
    const next = value === "auto" ? await api.chooseDialogueShot(projectId, key, "auto")
      : value === "voice_over" ? await api.chooseDialogueShot(projectId, key, "voice_over")
      : await api.chooseDialogueShot(projectId, key, "lipsync", value);
    setCoverage(next);
  });
  return (
    <section className="cf-dialogue" aria-label="Dialogue coverage">
      <h3>Dialogue coverage</h3>
      <p className={coverage.complete ? "cf-video-qa ok" : "cf-err-count"}>
        {coverage.complete
          ? `Every line is voiced by its character and ${coverage.summary.lipsync ? "lip-synced on a shot of them" : "voice-over"}.`
          : `${coverage.blocking.length} problem(s)${coverage.required ? " — the film cannot be finished until they are solved" : ""}.`}
        {" "}{coverage.summary.lipsync_approved}/{coverage.summary.lipsync} spoken lines lip-synced · {coverage.summary.voice_over} voice-over
      </p>
      <table className="cf-dialogue-table">
        <thead><tr><th>Line</th><th>Speaker · voice</th><th>Shown on</th><th>Lip sync</th><th>Problems</th></tr></thead>
        <tbody>
          {coverage.lines.map((l) => {
            const options = state.shots.filter((s) => s.scene === l.scene && s.shot_type !== "text_card");
            return (
              <tr key={l.line_key} className={l.problems.length ? "problem" : ""}>
                <td><small>{l.line_key}</small><br />“{l.text}”</td>
                <td><strong>{l.speaker}</strong><br /><small>
                  {l.voice ? `${l.voice.voice || "no voice"}${l.voice.voice_gender ? ` (${l.voice.voice_gender})` : ""}` : "no voice"}
                  {l.voice?.presentation && l.voice.presentation !== "narrator" ? ` for a ${l.voice.presentation}` : ""}
                  {l.take?.voice_heard ? ` · sounds ${l.take.voice_heard}` : ""}</small></td>
                <td>
                  <select aria-label={`Shot for ${l.line_key}`} disabled={working || state.locked}
                    value={l.mode === "voice_over" ? "voice_over" : l.shot_id ?? ""}
                    onChange={(e) => choose(l.line_key, e.target.value)}>
                    {l.mode === "lipsync" && !l.shot_id && <option value="">(no shot shows {l.speaker})</option>}
                    {options.map((s) => <option key={s.shot_id} value={s.shot_id}>
                      {s.shot_id.replace(/^P\d+-SB\d+-/, "")} · {s.shot_type.replaceAll("_", " ")} · {s.characters.join(", ") || "nobody"}</option>)}
                    <option value="voice_over">Voice-over (off screen)</option>
                    <option value="auto">Let the app choose</option>
                  </select>
                  <br /><small className="cf-muted">{l.reason}</small>
                </td>
                <td><span className={`cf-brief-pill ${l.lipsync.status === "approved" || l.lipsync.status === "not_needed" ? "approved" : "pending"}`}>
                  {LIPSYNC_TEXT[l.lipsync.status] ?? l.lipsync.status}</span></td>
                <td>{l.problems.map((p) => <div key={p} className="cf-muted">{p}</div>)}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </section>
  );
}

export default function VideoStudio({ projects, projectsLoading, projectsError, onOpenProject }: Props) {
  const active = useMemo(() => projects.filter((p) => !p.archived_at), [projects]);
  const [projectId, setProjectId] = useState<number | null>(() => takeRequestedProject("video"));
  const effectiveId = projectId ?? active[0]?.id ?? null;
  const project = active.find((p) => p.id === effectiveId) ?? null;
  const [state, setState] = useState<VideoState | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [working, setWorking] = useState(false);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [prompts, setPrompts] = useState<Record<string, string>>({});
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
  const speaking = (s: VideoShot) => (s.speaks?.length ?? 0) > 0;
  const animatable = (s: VideoShot) => s.shot_type !== "text_card" && s.image_asset_id !== null;
  const missing = state?.shots.filter((s) => animatable(s) && !speaking(s) && !s.clips.some((c) => c.status !== "rejected")).length ?? 0;
  const edited = (ids: string[]) => Object.fromEntries(ids.filter((id) => prompts[id]?.trim()).map((id) => [id, prompts[id].trim()]));

  return (
    <section className="content">
      <div className="welcome-row">
        <div>
          <div className="eyebrow"><Clapperboard size={15} /> VIDEO STUDIO</div>
          <h1>Video <span>Studio</span></h1>
          <p>Bring approved frames to life with the local video engine. Every shot moves; a shot whose character speaks
            gets a lip-sync clip of exactly that character's lines. Each clip is checked automatically for extra people
            and changing faces, then waits for you to watch it.</p>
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
          {notice && <div className="cf-dir-notice small" role="status"><span>{notice}</span></div>}

          {!state ? <div className="cf-empty-state"><LoaderCircle className="cf-spinner" size={25} /></div> : (
            <div className="cf-dir-steps">
              <ComfyUIStatusBar onOnline={() => { if (effectiveId !== null) void refresh(effectiveId); }} />
              <div className="cf-img-status">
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
                  <span>Each clip takes several minutes on the GPU (about 4–6 min on an RTX 3060). Text and image work wait
                    while clips are made. Queue a batch and come back later.</span></div>
              )}
              {!state.storyboard ? (
                <p className="cf-muted-note">{state.message ?? "Approve a storyboard and its images first."}</p>
              ) : (
                <>
                  <div className="cf-dir-controls">
                    <button className="primary-button" disabled={!canWork || working || missing === 0 || !!movementBlocked} data-tutorial="video-animate"
                      onClick={() => act(() => api.generateClips(effectiveId!, "missing", undefined,
                        edited(state.shots.map((s) => s.shot_id))))}>
                      <Sparkles size={16} /> Animate {missing} shot(s)
                    </button>
                    <button className="primary-button" disabled={!canWork || working || !!lipsyncBlocked}
                      title={lipsyncBlocked ?? "A lip-sync clip for every speaking shot that has none (see Dialogue coverage)."}
                      onClick={() => act(async () => {
                        const r = await api.lipSyncAll(effectiveId!);
                        setNotice(r.skipped.length ? `Queued ${r.queued}. Not possible yet: ${r.skipped.join(" ")}` : "");
                      })}>
                      <Mic size={16} /> Lip-sync every line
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

                  {effectiveId !== null && <DialoguePanel projectId={effectiveId} state={state} working={working} act={act} />}

                  <div className="cf-img-grid">
                    {state.shots.map((shot) => (
                      <article key={shot.shot_id} className={`cf-img-shot ${shot.approved_clip_id ? "approved" : ""}`}>
                        <header>
                          <label>
                            <input type="checkbox" checked={selected.has(shot.shot_id)} disabled={!canWork || !animatable(shot) || speaking(shot)}
                              aria-label={`Select ${shot.shot_id}`}
                              onChange={(e) => setSelected((prev) => {
                                const next = new Set(prev);
                                if (e.target.checked) next.add(shot.shot_id); else next.delete(shot.shot_id);
                                return next;
                              })} />
                            <strong>S{shot.scene} · {shot.shot_type.replaceAll("_", " ")}</strong>
                          </label>
                          <small>{shot.shot_id} · {shot.duration ?? "?"} s · {shot.characters.join(", ") || "nobody"}</small>
                        </header>
                        {shot.image_asset_id !== null
                          ? <img className="cf-video-frame" src={`${API_URL}/api/assets/${shot.image_asset_id}/file`} alt={`${shot.shot_id} approved frame`} loading="lazy" />
                          : <p className="cf-muted">{shot.shot_type === "text_card" ? "Text card: an intentional hold." : "No approved image yet (Image Studio)."}</p>}
                        {animatable(shot) && speaking(shot) && (
                          <div className="cf-video-lipsync">
                            <div>{shot.speaks!.map((l) => <small key={l.line_key}><Mic size={11} /> {l.speaker}: “{l.text}”</small>)}</div>
                            <button className="cf-stage-btn" disabled={!canWork || working || !!lipsyncBlocked}
                              title={lipsyncBlocked ?? "A new lip-sync clip of these lines on this shot."}
                              onClick={() => act(() => api.lipSync(effectiveId!, shot.shot_id))}>
                              <Mic size={12} /> Lip-sync clip
                            </button>
                          </div>
                        )}
                        {animatable(shot) && !speaking(shot) && (
                          <label className="cf-video-prompt">
                            <span>Motion</span>
                            <textarea rows={3} value={prompts[shot.shot_id] ?? shot.motion_prompt} disabled={!canWork}
                              onChange={(e) => setPrompts((p) => ({ ...p, [shot.shot_id]: e.target.value }))} />
                          </label>
                        )}
                        {shot.job && shot.job.status === "failed" && <div className="cf-stage-error">Failed — flagged for review: {shot.job.error}</div>}
                        {shot.job && ["queued", "running"].includes(shot.job.status) && (
                          <div className="cf-dir-job"><LoaderCircle className="cf-spinner" size={14} />
                            {shot.job.status === "queued" ? " Queued" : " Generating"} {shot.job.mode === "lipsync" ? "lip-sync" : "movement"} clip…</div>
                        )}
                        <div className="cf-variants">
                          {shot.clips.map((c) => <ClipCard key={c.id} clip={c} shot={shot} locked={state.locked} working={working} act={act} />)}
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
