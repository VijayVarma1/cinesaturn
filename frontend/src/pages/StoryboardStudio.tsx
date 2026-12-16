import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  CheckCircle2,
  Clapperboard,
  Download,
  Fingerprint,
  Images,
  LoaderCircle,
  Lock,
  LockOpen,
  Pencil,
  RefreshCw,
  ShieldAlert,
  TriangleAlert,
  WandSparkles,
} from "lucide-react";

import { api, API_URL } from "../api/client";
import type { Project, StoryboardShot, StoryboardState, VisualIdentityView } from "../types";
import { takeRequestedProject } from "../navigation";

type Props = {
  projects: Project[];
  projectsLoading: boolean;
  projectsError: string;
  onOpenProject: (project: Project) => void;
};

function isBusy(s: StoryboardState | null) {
  if (!s) return false;
  const job = s.identity_job && ["queued", "running"].includes(s.identity_job.status);
  const sb = s.storyboard;
  const planning = !!sb && (sb.generation_status === "generating" || sb.scenes.some((x) => x.status === "pending" || x.status === "generating"));
  return !!job || planning || (s.reference_jobs_running ?? 0) > 0;
}

function pollWhileBusy(id: number, timer: { current: number | undefined }, onState: (s: StoryboardState) => void, onError: (m: string) => void) {
  window.clearTimeout(timer.current);
  timer.current = window.setTimeout(async () => {
    try {
      const next = await api.storyboardState(id);
      onState(next);
      if (isBusy(next)) pollWhileBusy(id, timer, onState, onError);
    } catch (err) {
      onError(err instanceof Error ? err.message : "Lost connection to the backend.");
    }
  }, 2500);
}

const label = (v: string) => v.replaceAll("_", " ");

function IdentityCard({ identity, busy, onSave, onLock, onUpload, onGenerate, onPick, onClear }: {
  identity: VisualIdentityView;
  busy: boolean;
  onSave: (fragment: string, presentation?: string, age?: string) => Promise<void>;
  onLock: (locked: boolean) => Promise<void>;
  onUpload: (file: File) => Promise<void>;
  onGenerate: () => Promise<void>;
  onPick: (assetId: number) => Promise<void>;
  onClear: () => Promise<void>;
}) {
  const fileInput = useRef<HTMLInputElement>(null);
  const [editing, setEditing] = useState(false);
  const [fragment, setFragment] = useState(identity.prompt_fragment);
  const [presentation, setPresentation] = useState(identity.attributes?.presentation ?? "");
  const [age, setAge] = useState(identity.attributes?.age ?? "");
  const character = identity.kind === "character";
  return (
    <div className={`cf-identity ${identity.locked ? "locked" : ""}`}>
      <div className="cf-identity-top">
        <span className="cf-identity-kind">{identity.kind}</span>
        <strong>{identity.name}</strong>
        <small>v{identity.version} · {identity.source}</small>
        {identity.locked ? <span className="cf-brief-pill approved"><Lock size={11} /> Locked</span>
          : <span className="cf-brief-pill pending">Unlocked</span>}
      </div>
      {identity.attributes?.appearance && <p className="cf-muted">{identity.attributes.appearance}</p>}
      {character && !editing && (
        <p className="cf-identity-who">
          {identity.attributes?.presentation ? `A ${identity.attributes.presentation.replace("_", "-")}` : "Man, woman, boy or girl not set"}
          {identity.attributes?.age ? `, ${identity.attributes.age}` : ""}
        </p>
      )}
      {identity.warnings?.map((w) => <div key={w} className="cf-err-count">{w}</div>)}
      {editing ? (
        <>
          <textarea rows={3} value={fragment} maxLength={600} onChange={(e) => setFragment(e.target.value)} />
          {character && (
            <div className="cf-identity-who-edit">
              <label>Is a
                <select aria-label={`${identity.name} is a`} value={presentation} onChange={(e) => setPresentation(e.target.value)}>
                  <option value="">(choose)</option>
                  {["man", "woman", "boy", "girl", "non_human", "other"].map((p) => <option key={p} value={p}>{p.replace("_", "-")}</option>)}
                </select>
              </label>
              <label>Age
                <input aria-label={`${identity.name} age`} value={age} maxLength={40} placeholder="e.g. late 70s" onChange={(e) => setAge(e.target.value)} />
              </label>
            </div>
          )}
          <div className="cf-form-actions">
            <button className="cf-cancel-button" onClick={() => { setEditing(false); setFragment(identity.prompt_fragment); }}>Cancel</button>
            <button className="primary-button" disabled={busy}
              onClick={async () => { await onSave(fragment, character ? presentation : undefined, character ? age : undefined); setEditing(false); }}>Save</button>
          </div>
        </>
      ) : (
        <p className="cf-identity-fragment">{identity.prompt_fragment}</p>
      )}
      {identity.locked && (
        <div className="cf-identity-reference">
          {identity.reference ? (
            <figure>
              <img src={`${API_URL}/api/assets/${identity.reference.asset_id}/file`} alt={`${identity.name} reference`} />
              <figcaption>Reference · {identity.reference.origin.replaceAll("_", " ")}</figcaption>
            </figure>
          ) : character ? (
            <div className="cf-err-count">Portrait required: pick or upload one before this character's shots can be drawn,
              so they look the same in every shot.</div>
          ) : <small className="cf-muted">No reference image. Shots are generated from the text description only.</small>}
          {(identity.reference_candidates?.length ?? 0) > 0 && (
            <div className="cf-variants">
              {identity.reference_candidates!.map((c) => (
                <figure key={c.asset_id} className="cf-variant">
                  <img src={`${API_URL}/api/assets/${c.asset_id}/file`} alt={`${identity.name} candidate ${c.variant + 1}`} loading="lazy" />
                  <button className="cf-stage-btn" disabled={busy} onClick={() => onPick(c.asset_id)}>Use as reference</button>
                </figure>
              ))}
            </div>
          )}
          <div className="cf-sp-actions">
            <input ref={fileInput} type="file" accept="image/png,image/jpeg,image/webp" hidden
              onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) void onUpload(f); }} />
            <button className="cf-stage-btn" disabled={busy} onClick={() => fileInput.current?.click()}
              title="A real photo of the product, person or place.">Upload reference</button>
            <button className="cf-stage-btn" disabled={busy} onClick={() => onGenerate()}
              title="Generates two clean images of this identity alone; you pick one.">Generate candidates</button>
            {identity.reference && <button className="cf-stage-btn" disabled={busy} onClick={() => onClear()}>Remove reference</button>}
          </div>
        </div>
      )}
      <div className="cf-sp-actions">
        {!identity.locked && !editing && (
          <button className="cf-stage-btn" disabled={busy} onClick={() => setEditing(true)}><Pencil size={12} /> Edit</button>
        )}
        <button className={`cf-stage-btn ${identity.locked ? "" : "primary"}`} disabled={busy || editing}
          onClick={() => onLock(!identity.locked)}>
          {identity.locked ? <><LockOpen size={12} /> Unlock</> : <><Lock size={12} /> Lock</>}
        </button>
      </div>
    </div>
  );
}

function ShotCard({ shot, index }: { shot: StoryboardShot; index: number }) {
  const [showSpec, setShowSpec] = useState(false);
  return (
    <div className="cf-shot">
      <div className="cf-shot-head">
        <span className="cf-scene-num">{index}</span>
        <strong>{label(shot.shot_type)}</strong>
        <span>{label(shot.camera_angle)} · {label(shot.movement)}{shot.lens ? ` · ${shot.lens}` : ""}</span>
        <span className="cf-shot-dur">{shot.duration_seconds.toFixed(1)}s</span>
      </div>
      <p>{shot.description}</p>
      <small className="cf-muted">
        {[shot.characters.join(", "), shot.location, shot.props.join(", ")].filter(Boolean).join(" · ")}
        {shot.lighting && ` · light: ${shot.lighting}`}
      </small>
      {shot.image_spec.disclosure_label && (
        <div className="cf-disclosure"><ShieldAlert size={12} /> {shot.image_spec.disclosure_label}</div>
      )}
      {shot.on_screen_text && <div className="cf-muted">On-screen text: “{shot.on_screen_text}”</div>}
      <button className="text-button" onClick={() => setShowSpec((v) => !v)}>
        {showSpec ? "Hide" : "Show"} image prompt
      </button>
      {showSpec && (
        <div className="cf-spec">
          <code>{shot.image_spec.prompt}</code>
          <small>Negative: {shot.image_spec.negative_prompt}</small>
          <small>{shot.image_spec.width}×{shot.image_spec.height} · seed {shot.image_spec.seed} · {shot.shot_id}</small>
        </div>
      )}
    </div>
  );
}

export default function StoryboardStudio({ projects, projectsLoading, projectsError, onOpenProject }: Props) {
  const active = useMemo(() => projects.filter((p) => !p.archived_at), [projects]);
  const [projectId, setProjectId] = useState<number | null>(() => takeRequestedProject("storyboard"));
  const effectiveId = projectId ?? active[0]?.id ?? null;
  const project = active.find((p) => p.id === effectiveId) ?? null;
  const [state, setState] = useState<StoryboardState | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [ack, setAck] = useState<number | null>(null);
  const [notes, setNotes] = useState<Record<number, string>>({});
  const timer = useRef<number | undefined>(undefined);

  const refresh = useCallback(async (id: number) => {
    const next = await api.storyboardState(id);
    setState(next);
    if (isBusy(next)) pollWhileBusy(id, timer, setState, setError);
  }, []);

  useEffect(() => {
    if (effectiveId === null) return;
    let cancelled = false;
    const pending = timer;
    api.storyboardState(effectiveId)
      .then((next) => {
        if (cancelled) return;
        setState(next);
        setError("");
        if (isBusy(next)) pollWhileBusy(effectiveId, timer, setState, setError);
      })
      .catch((err) => { if (!cancelled) setError(err instanceof Error ? err.message : "Unable to load the storyboard."); });
    return () => { cancelled = true; window.clearTimeout(pending.current); };
  }, [effectiveId]);

  async function act(action: () => Promise<unknown>) {
    if (effectiveId === null) return;
    setBusy(true);
    setError("");
    try {
      await action();
      await refresh(effectiveId);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Action failed.");
    } finally {
      setBusy(false);
    }
  }

  const working = isBusy(state);
  const sb = state?.storyboard ?? null;
  const identityJobRunning = !!state?.identity_job && ["queued", "running"].includes(state.identity_job.status);
  const ready = sb?.scenes.filter((s) => s.status === "ready").length ?? 0;
  const failed = sb?.scenes.filter((s) => s.status === "failed").length ?? 0;
  const editable = !!sb && sb.status === "draft" && sb.current && !working && !state?.locked;

  return (
    <section className="content">
      <div className="welcome-row">
        <div>
          <div className="eyebrow"><Images size={15} /> STORYBOARD & SHOT PLANNING</div>
          <h1>Storyboard <span>Studio</span></h1>
          <p>Locked visual identities, shot lists from the approved screenplay, and image-ready specifications.</p>
        </div>
      </div>

      {projectsError ? <div className="cf-alert" role="alert"><span>{projectsError}</span></div>
        : projectsLoading && active.length === 0 ? <div className="cf-empty-state"><LoaderCircle className="cf-spinner" size={25} /></div>
        : active.length === 0 ? <div className="cf-empty-state"><h3>No projects yet</h3></div>
        : (
        <>
          <div className="cf-toolbar">
            <select value={effectiveId ?? ""} onChange={(e) => { setState(null); setProjectId(Number(e.target.value)); }}>
              {active.map((p) => <option key={p.id} value={p.id}>{p.title} · {p.workflow_name}</option>)}
            </select>
            {project && <button className="text-button" onClick={() => onOpenProject(project)}>Open project</button>}
          </div>

          {error && <div className="cf-alert" role="alert"><span>{error}</span></div>}

          {!state ? <div className="cf-empty-state"><LoaderCircle className="cf-spinner" size={25} /></div> : (
            <div className="cf-dir-steps">
              <section className="cf-dir-step" data-tutorial="storyboard-identities">
                <header>
                  <span className={`cf-step-num ${state.missing_or_unlocked.length === 0 && state.identities.length ? "done" : ""}`}>1</span>
                  <h2>Visual identities</h2>
                </header>
                <p className="cf-muted-note">
                  One canonical look per character, location and recurring prop. Shots only reference these; their
                  text is inserted into every image prompt. Lock each identity once it is right.
                </p>
                <div className="cf-dir-controls">
                  <button className="primary-button" disabled={!state.plan_approved || busy || identityJobRunning}
                    onClick={() => act(() => api.proposeIdentities(effectiveId!))}>
                    <Fingerprint size={16} /> {state.identities.length ? "Propose again (unlocked only)" : "Propose identities"}
                  </button>
                  {!state.plan_approved && <span className="cf-muted">Needs an approved production plan.</span>}
                  {identityJobRunning && <span className="cf-muted"><LoaderCircle className="cf-spinner" size={14} /> Designing identities…</span>}
                  {state.identity_job?.status === "failed" && <span className="cf-err-count">{state.identity_job.error}</span>}
                </div>
                {state.missing_or_unlocked.length > 0 && state.identities.length > 0 && (
                  <div className="cf-dir-notice small warn"><TriangleAlert size={14} />
                    <span>Still to lock: {state.missing_or_unlocked.join("; ")}</span></div>
                )}
                <div className="cf-identity-grid">
                  {state.identities.map((identity) => (
                    <IdentityCard key={`${identity.id}-${identity.version}`} identity={identity} busy={busy}
                      onSave={(fragment, presentation, age) => act(() => api.editIdentity(effectiveId!, identity.id, fragment, presentation, age))}
                      onLock={(locked) => act(() => api.lockIdentity(effectiveId!, identity.id, locked))}
                      onUpload={(file) => act(() => api.uploadReference(effectiveId!, identity.id, file))}
                      onGenerate={() => act(() => api.generateReferences(effectiveId!, identity.id))}
                      onPick={(assetId) => act(() => api.setReference(effectiveId!, identity.id, assetId))}
                      onClear={() => act(() => api.clearReference(effectiveId!, identity.id))} />
                  ))}
                </div>
              </section>

              {state.locked && (
                <div className="cf-dir-notice small"><Lock size={16} />
                  <span>The Storyboard stage is in review or approved, so this storyboard is locked.</span></div>
              )}

              <section className="cf-dir-step" data-tutorial="storyboard-plan">
                <header>
                  <span className={`cf-step-num ${state.approved_id ? "done" : ""}`}>2</span>
                  <h2>Shot lists {sb && <small className="cf-muted">v{sb.version}</small>}</h2>
                </header>
                <div className="cf-dir-controls">
                  <button className="primary-button"
                    disabled={!state.screenplay || state.missing_or_unlocked.length > 0 || working || busy || state.locked}
                    onClick={() => act(() => api.generateStoryboard(effectiveId!))}>
                    <Clapperboard size={16} /> {sb ? "Plan a new version" : "Plan shots"}
                  </button>
                  {!state.screenplay && <span className="cf-muted">Needs an approved screenplay.</span>}
                </div>

                {sb && (
                  <>
                    <div className="cf-sp-summary">
                      <span className={`cf-brief-pill ${sb.status === "approved" ? "approved" : ""}`}>{sb.status}</span>
                      <span>{ready}/{sb.scenes.length} scenes · {sb.shot_count} shots · {Math.floor(sb.total_seconds / 60)}m {sb.total_seconds % 60}s</span>
                      {sb.warning_count > 0 && <span className="cf-warn-count">{sb.warning_count} warning(s)</span>}
                      {sb.error_count > 0 && <span className="cf-err-count">{sb.error_count} blocking</span>}
                      {!sb.current && <span className="cf-err-count">Screenplay or an identity changed since planning</span>}
                      {ready > 0 && <>
                        <a className="cf-stage-btn" href={api.storyboardSpecsUrl(effectiveId!, sb.id)}><Download size={13} /> Image specs (JSON)</a>
                        <a className="cf-stage-btn" href={api.storyboardCsvUrl(effectiveId!, sb.id)}><Download size={13} /> Shot list (CSV)</a>
                      </>}
                      {failed > 0 && !working && sb.status === "draft" && (
                        <button className="cf-stage-btn" disabled={busy} onClick={() => act(() => api.regenerateStoryboardFailed(effectiveId!, sb.id))}>
                          <RefreshCw size={13} /> Retry {failed} failed
                        </button>
                      )}
                    </div>
                    {working && <div className="cf-dir-job"><LoaderCircle className="cf-spinner" size={18} />
                      <span>Planning shots scene by scene ({ready}/{sb.scenes.length})…</span></div>}

                    <div className="cf-sp-scenes">
                      {sb.scenes.map((scene) => (
                        <article key={`${scene.number}-${scene.revision}`} className={`cf-sp-scene ${scene.status}`}>
                          <header>
                            <div>
                              <span className="cf-scene-num">{scene.number}</span>
                              <strong>{scene.title}</strong>
                              <small>{scene.heading}</small>
                            </div>
                            <div className="cf-sp-scene-meta">
                              <span>{scene.shots.length} shots</span>
                              <span>{scene.checks.total_seconds}s of ~{scene.target_seconds}s</span>
                              {scene.revision > 1 && <span>rev {scene.revision}</span>}
                            </div>
                          </header>
                          {(scene.status === "pending" || scene.status === "generating") &&
                            <div className="cf-dir-job"><LoaderCircle className="cf-spinner" size={16} /> {scene.status === "pending" ? "Waiting…" : "Planning shots…"}</div>}
                          {scene.error && <div className={scene.status === "failed" ? "cf-stage-error" : "cf-dir-notice small warn"}>{scene.error}</div>}
                          {scene.status === "failed" && sb.status === "draft" && sb.current && !working && !state.locked && (
                            <div className="cf-sp-actions">
                              <button className="cf-stage-btn primary" disabled={busy}
                                onClick={() => act(() => api.regenerateStoryboardFailed(effectiveId!, sb.id))}>
                                <RefreshCw size={13} /> Retry this scene
                              </button>
                              <small>Only failed scenes are re-planned; the other scenes are kept.</small>
                            </div>
                          )}
                          {scene.checks.errors.length > 0 && <ul className="cf-plan-errors">{scene.checks.errors.map((e, i) => <li key={i}><TriangleAlert size={13} /> {e}</li>)}</ul>}
                          {scene.checks.warnings.length > 0 && <ul className="cf-plan-warnings">{scene.checks.warnings.map((w, i) => <li key={i}><TriangleAlert size={13} /> {w}</li>)}</ul>}
                          <div className="cf-shot-grid">
                            {scene.shots.map((shot, i) => <ShotCard key={shot.shot_id} shot={shot} index={i + 1} />)}
                          </div>
                          {editable && scene.status === "ready" && (
                            <div className="cf-sb-revise">
                              <textarea rows={1} placeholder="Revision notes for this scene's shots…" maxLength={2000}
                                value={notes[scene.number] ?? ""} onChange={(e) => setNotes((n) => ({ ...n, [scene.number]: e.target.value }))} />
                              <button className="cf-stage-btn" disabled={busy || !(notes[scene.number] ?? "").trim()}
                                onClick={() => act(async () => {
                                  await api.reviseStoryboardScene(effectiveId!, sb.id, scene.number, notes[scene.number]);
                                  setNotes((n) => ({ ...n, [scene.number]: "" }));
                                })}>
                                <WandSparkles size={13} /> Re-plan scene
                              </button>
                            </div>
                          )}
                        </article>
                      ))}
                    </div>

                    {sb.status === "draft" && sb.current && !working && (
                      <div className="cf-sp-approve">
                        {sb.warning_count > 0 && (
                          <label className="cf-ack">
                            <input type="checkbox" checked={ack === sb.id} disabled={state.locked}
                              onChange={(e) => setAck(e.target.checked ? sb.id : null)} />
                            I have reviewed the {sb.warning_count} warning(s) and accept them.
                          </label>
                        )}
                        <button className="primary-button"
                          disabled={state.locked || busy || ready !== sb.scenes.length || sb.error_count > 0 || (sb.warning_count > 0 && ack !== sb.id)}
                          onClick={() => act(() => api.approveStoryboard(effectiveId!, sb.id, ack === sb.id))}>
                          <CheckCircle2 size={16} /> Approve storyboard
                        </button>
                      </div>
                    )}
                    {sb.approval?.acknowledged_at && (
                      <p className="cf-muted-note">Approved with {sb.approval.warnings_acknowledged.length} acknowledged warning(s).</p>
                    )}
                  </>
                )}
              </section>
            </div>
          )}
        </>
      )}
    </section>
  );
}
