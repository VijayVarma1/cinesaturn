import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  CheckCircle2,
  Clapperboard,
  ClipboardCheck,
  Clock,
  FolderOpen,
  LoaderCircle,
  Lock,
  Plus,
  ShieldAlert,
  Sparkles,
  TriangleAlert,
  WandSparkles,
} from "lucide-react";

import { api } from "./api/client";
import "./styles/concepts.css";
import {
  ConceptCard,
  ConceptEditor,
  ConceptViewer,
  ProposalReview,
  RefinePanel,
  VersionHistory,
} from "./director/ConceptPanels";
import type { ConceptVersion, DirectorState, GenerationJob, Project } from "./types";
import { takeRequestedProject } from "./navigation";

type ConceptPanel =
  | { kind: "view"; version: ConceptVersion }
  | { kind: "edit" | "refine" | "review" | "history"; conceptId: string };

type Props = {
  projects: Project[];
  projectsLoading: boolean;
  projectsError: string;
  onOpenProject: (project: Project) => void;
  onCreateProject: () => void;
};

const ACTIVE: GenerationJob["status"][] = ["queued", "running"];

function isWorking(state: DirectorState) {
  return !!state.last_job && ACTIVE.includes(state.last_job.status);
}

/** Re-fetch every 2 s while a director job is queued or running. */
function pollWhileWorking(
  projectId: number,
  timer: { current: number | undefined },
  onState: (state: DirectorState) => void,
  onError: (message: string) => void,
) {
  window.clearTimeout(timer.current);
  timer.current = window.setTimeout(async () => {
    try {
      const next = await api.directorState(projectId);
      onState(next);
      if (isWorking(next)) pollWhileWorking(projectId, timer, onState, onError);
    } catch (err) {
      onError(err instanceof Error ? err.message : "Lost connection to the backend.");
    }
  }, 2000);
}

function seconds(value: number) {
  const m = Math.floor(value / 60);
  const s = value % 60;
  return m ? `${m}m ${s.toString().padStart(2, "0")}s` : `${s}s`;
}

function Elapsed({ since }: { since: string }) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, []);
  return <>{seconds(Math.max(0, Math.round((now - new Date(since).getTime()) / 1000)))}</>;
}

export default function AIDirector({ projects, projectsLoading, projectsError, onOpenProject, onCreateProject }: Props) {
  const activeProjects = useMemo(() => projects.filter((p) => !p.archived_at), [projects]);
  const [projectId, setProjectId] = useState<number | null>(() => takeRequestedProject("ai-director"));
  const effectiveId = projectId ?? activeProjects[0]?.id ?? null;
  const project = activeProjects.find((p) => p.id === effectiveId) ?? null;

  const [state, setState] = useState<DirectorState | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [count, setCount] = useState(3);
  const [conceptDirection, setConceptDirection] = useState("");
  const [planDirection, setPlanDirection] = useState("");
  const [ackPlanId, setAckPlanId] = useState<number | null>(null);
  const [panel, setPanel] = useState<ConceptPanel | null>(null);
  const [panelError, setPanelError] = useState("");
  const timer = useRef<number | undefined>(undefined);

  const load = useCallback(async (id: number) => {
    const next = await api.directorState(id);
    setState(next);
    window.clearTimeout(timer.current);
    if (isWorking(next)) pollWhileWorking(id, timer, setState, setError);
  }, []);

  useEffect(() => {
    if (effectiveId === null) return;
    let cancelled = false;
    api
      .directorState(effectiveId)
      .then((next) => {
        if (cancelled) return;
        setState(next);
        setError("");
        if (isWorking(next)) pollWhileWorking(effectiveId, timer, setState, setError);
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof Error ? err.message : "Unable to load the AI Director.");
      });
    return () => {
      cancelled = true;
      window.clearTimeout(timer.current);
    };
  }, [effectiveId]);

  async function act(action: () => Promise<unknown>) {
    if (effectiveId === null) return;
    setBusy(true);
    setError("");
    try {
      await action();
      await load(effectiveId);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Action failed.");
    } finally {
      setBusy(false);
    }
  }

  /** Like act(), but keeps errors inside the open panel and closes the panel only on success. */
  async function panelAct(action: () => Promise<unknown>, closeOnSuccess = true) {
    if (effectiveId === null) return;
    setBusy(true);
    setPanelError("");
    try {
      await action();
      await load(effectiveId);
      if (closeOnSuccess) setPanel(null);
    } catch (err) {
      setPanelError(err instanceof Error ? err.message : "Action failed.");
    } finally {
      setBusy(false);
    }
  }

  const job = state?.last_job ?? null;
  const working = !!job && ACTIVE.includes(job.status);
  const canDirect = !!state && state.enabled && state.brief.approved && !state.locked && !working;
  const concepts = state?.concepts ?? null;
  const plan = state?.plan ?? null;
  const planContent = plan?.content ?? null;
  const conceptItems = state?.concept_versions ?? [];
  const conceptJob = state?.active_concept_job ?? null;
  const canEditConcepts = canDirect && !!concepts && !concepts.stale && concepts.status !== "superseded";
  const panelItem = panel && panel.kind !== "view" ? conceptItems.find((c) => c.concept_id === panel.conceptId) ?? null : null;
  const selectedConcept = state?.selected?.concept ?? null;
  const planVersionMatches = (() => {
    if (!plan || !selectedConcept) return false;
    const made = plan.content.concept;
    if (made.version_id === undefined || made.version_id === null) return (selectedConcept.version ?? 1) === 1;
    return made.version_id === selectedConcept.version_id;
  })();
  const planIsCurrent =
    !!plan && !!state?.selected && plan.based_on_output_id === state.selected.output_id &&
    plan.content.concept.id === state.selected.concept.id && plan.status !== "superseded" && planVersionMatches;

  return (
    <div className="ai-director">
      <div className="ai-director-header">
        <div>
          <div className="ai-eyebrow">
            <Sparkles size={15} /> AI POWERED FILM DEVELOPMENT
          </div>
          <h1>AI Director</h1>
          <p>From an approved brief to concepts and a production plan. You decide what goes into production.</p>
        </div>
        <div className="ai-director-icon">
          <Clapperboard size={36} />
        </div>
      </div>

      {projectsError ? (
        <div className="cf-alert" role="alert"><span>{projectsError}</span></div>
      ) : projectsLoading && activeProjects.length === 0 ? (
        <div className="cf-empty-state"><LoaderCircle className="cf-spinner" size={25} /></div>
      ) : activeProjects.length === 0 ? (
        <div className="cf-empty-state">
          <FolderOpen size={32} />
          <h3>No projects yet</h3>
          <p>The AI Director works from a project's approved creative brief.</p>
          <button className="primary-button" onClick={onCreateProject}><Plus size={17} /> Create a project</button>
        </div>
      ) : (
        <>
          <div className="cf-toolbar">
            <select value={effectiveId ?? ""} onChange={(e) => { setState(null); setProjectId(Number(e.target.value)); }}>
              {activeProjects.map((p) => (
                <option key={p.id} value={p.id}>{p.title} · {p.workflow_name}</option>
              ))}
            </select>
            {project && (
              <button className="text-button" onClick={() => onOpenProject(project)}>Open project</button>
            )}
          </div>

          {error && <div className="cf-alert" role="alert"><span>{error}</span></div>}

          {!state ? (
            <div className="cf-empty-state"><LoaderCircle className="cf-spinner" size={25} /></div>
          ) : !state.enabled ? (
            <div className="cf-dir-notice">
              <ShieldAlert size={20} />
              <div>
                <strong>The AI Director is not available for {state.workflow_name}</strong>
                <p>{state.disabled_reason}</p>
              </div>
            </div>
          ) : (
            <div className="cf-dir-steps">
              {/* ---- Step 1: brief ------------------------------------------------ */}
              <section className="cf-dir-step">
                <header>
                  <span className={`cf-step-num ${state.brief.approved ? "done" : ""}`}>1</span>
                  <h2>Approved creative brief</h2>
                </header>
                {state.brief.approved ? (
                  <div className="cf-brief-summary">
                    <span className="cf-brief-pill approved"><Lock size={12} /> Version {state.brief.version} approved</span>
                    <dl>
                      {Object.entries(state.brief.data ?? {}).map(([key, value]) => (
                        <div key={key}>
                          <dt>{key.replaceAll("_", " ")}</dt>
                          <dd>{Array.isArray(value) ? value.join(", ") : String(value)}</dd>
                        </div>
                      ))}
                    </dl>
                  </div>
                ) : (
                  <p className="cf-muted-note">
                    Complete the brief and approve the Creative brief stage first.{" "}
                    {project && <button className="text-button" onClick={() => onOpenProject(project)}>Open project</button>}
                  </p>
                )}
              </section>

              {/* ---- job status --------------------------------------------------- */}
              {job && (working || job.status === "failed") && (
                <div className={`cf-dir-job ${job.status}`}>
                  {working ? (
                    <>
                      <LoaderCircle className="cf-spinner" size={18} />
                      <span>
                        {conceptJob?.kind === "concept_refine" ? `Revising ${conceptJob.concept_id} with AI`
                          : conceptJob?.kind === "concept_regenerate" ? `Writing a replacement for ${conceptJob.concept_id}`
                            : job.task === "creative_concept" ? "Developing concepts" : "Writing the production plan"} with{" "}
                        {job.model_id}… <Elapsed since={job.created_at} />
                        {job.status === "queued" && " (waiting for the GPU)"}
                      </span>
                    </>
                  ) : (
                    <>
                      <TriangleAlert size={18} />
                      <span><strong>Last generation failed:</strong> {job.error_message}</span>
                    </>
                  )}
                </div>
              )}

              {state.locked && (
                <div className="cf-dir-notice small">
                  <Lock size={16} />
                  <span>The story stage is in review or approved, so the direction is locked. Reopen the stage in the project pipeline to change it.</span>
                </div>
              )}

              {/* ---- Step 2: concepts -------------------------------------------- */}
              <section className="cf-dir-step" data-tutorial="director-concepts">
                <header>
                  <span className={`cf-step-num ${state.selected ? "done" : ""}`}>2</span>
                  <h2>Concepts</h2>
                </header>
                <div className="cf-dir-controls">
                  <label>
                    Concepts
                    <select value={count} onChange={(e) => setCount(Number(e.target.value))} disabled={!canDirect}>
                      {[2, 3, 4, 5].map((n) => <option key={n} value={n}>{n}</option>)}
                    </select>
                  </label>
                  <input
                    placeholder="Optional direction, e.g. 'one concept should be told without dialogue'"
                    value={conceptDirection}
                    maxLength={2000}
                    onChange={(e) => setConceptDirection(e.target.value)}
                    disabled={!canDirect}
                  />
                  <button
                    className="primary-button"
                    disabled={!canDirect || busy}
                    onClick={() => act(() => api.generateConcepts(effectiveId!, count, conceptDirection))}
                  >
                    <WandSparkles size={16} /> {concepts ? "Generate new concepts" : "Generate concepts"}
                  </button>
                </div>

                {concepts && (
                  <>
                    <p className="cf-muted-note">
                      Version {concepts.version} · {concepts.model_id} · {new Date(concepts.created_at).toLocaleString()}
                      {concepts.direction && ` · Direction: “${concepts.direction}”`}
                    </p>
                    {concepts.stale && (
                      <div className="cf-dir-notice small warn">
                        <TriangleAlert size={16} />
                        <span>These concepts were made from brief version {concepts.brief_version}. The brief has changed since; generate new concepts.</span>
                      </div>
                    )}
                    <p className="cf-muted-note">
                      Review each concept, then edit it, improve it with AI, regenerate it or duplicate it. Every change
                      is saved as a new version; approve the exact version that should go into the production plan.
                    </p>
                    <div className="cf-concept-grid">
                      {conceptItems.map((item) => (
                        <ConceptCard
                          key={item.concept_id}
                          item={item}
                          canEdit={canEditConcepts}
                          canApprove={canEditConcepts}
                          busy={busy}
                          working={conceptJob?.concept_id === item.concept_id
                            ? (conceptJob.kind === "concept_refine" ? "refine" : "regenerate") : null}
                          onView={() => item.current && setPanel({ kind: "view", version: item.current })}
                          onEdit={() => { setPanelError(""); setPanel({ kind: "edit", conceptId: item.concept_id }); }}
                          onRefine={() => { setPanelError(""); setPanel({ kind: "refine", conceptId: item.concept_id }); }}
                          onRegenerate={(direction) => act(() => api.regenerateConcept(effectiveId!, concepts.id, item.concept_id, direction))}
                          onDuplicate={() => item.current && act(() => api.duplicateConcept(effectiveId!, concepts.id, item.current!.id))}
                          onHistory={() => { setPanelError(""); setPanel({ kind: "history", conceptId: item.concept_id }); }}
                          onReview={() => { setPanelError(""); setPanel({ kind: "review", conceptId: item.concept_id }); }}
                          onApprove={() => item.current && act(() => api.selectConcept(effectiveId!, concepts.id, item.concept_id, item.current!.id))}
                        />
                      ))}
                    </div>
                  </>
                )}
              </section>

              {/* ---- Step 3: production plan ------------------------------------- */}
              <section className="cf-dir-step">
                <header>
                  <span className={`cf-step-num ${state.approved_plan_id ? "done" : ""}`}>3</span>
                  <h2>Production plan</h2>
                </header>
                {!state.selected ? (
                  <p className="cf-muted-note">Approve a concept version to plan the production.</p>
                ) : (
                  <div className="cf-dir-controls">
                    <span className="cf-muted">
                      For: <strong>{state.selected.concept.title}</strong> ({state.selected.concept.id} · approved version{" "}
                      {state.selected.concept.version ?? 1})
                    </span>
                    <input
                      placeholder="Optional direction for the plan"
                      value={planDirection}
                      maxLength={2000}
                      onChange={(e) => setPlanDirection(e.target.value)}
                      disabled={!canDirect}
                    />
                    <button
                      className="primary-button"
                      disabled={!canDirect || busy}
                      onClick={() => act(() => api.generatePlan(effectiveId!, planDirection))}
                    >
                      <ClipboardCheck size={16} /> {planIsCurrent ? "Regenerate plan" : "Generate plan"}
                    </button>
                  </div>
                )}

                {plan && planContent && (
                  <div className={`cf-plan ${planIsCurrent ? "" : "outdated"}`}>
                    <div className="cf-plan-head">
                      <div>
                        <h3>{planContent.title}</h3>
                        <small>
                          Version {plan.version} · for {planContent.concept.title} ({planContent.concept.id} v
                          {planContent.concept.version ?? 1}) · {plan.model_id}
                        </small>
                      </div>
                      {plan.status === "approved" && state.approved_plan_id === plan.id ? (
                        <span className="cf-brief-pill approved"><CheckCircle2 size={12} /> Approved</span>
                      ) : plan.status === "superseded" || !planIsCurrent ? (
                        <span className="cf-brief-pill">Not for the approved concept version</span>
                      ) : (
                        <button
                          className="primary-button"
                          disabled={
                            !canDirect || busy || (planContent.validation.errors ?? []).length > 0 ||
                            (planContent.validation.warnings.length > 0 && ackPlanId !== plan.id)
                          }
                          onClick={() => act(() => api.approvePlan(effectiveId!, plan.id, ackPlanId === plan.id))}
                        >
                          <CheckCircle2 size={16} /> Approve plan
                        </button>
                      )}
                    </div>

                    <p>{planContent.summary}</p>

                    <div className="cf-plan-duration">
                      <Clock size={14} />
                      Scenes total {seconds(planContent.validation.scene_total_seconds)}
                      {planContent.validation.target_seconds
                        ? ` · brief target ${seconds(planContent.validation.target_seconds)}`
                        : ""}
                    </div>

                    {(planContent.validation.errors ?? []).length > 0 && (
                      <ul className="cf-plan-errors">
                        {(planContent.validation.errors ?? []).map((e, i) => (
                          <li key={i}><TriangleAlert size={13} /> <strong>Blocking:</strong> {e}</li>
                        ))}
                        <li className="cf-hint">Regenerate the plan; this one cannot be approved.</li>
                      </ul>
                    )}
                    {planContent.validation.warnings.length > 0 && (
                      <ul className="cf-plan-warnings">
                        {planContent.validation.warnings.map((w, i) => (
                          <li key={i}><TriangleAlert size={13} /> {w}</li>
                        ))}
                      </ul>
                    )}
                    {plan.status === "draft" && planIsCurrent && !(planContent.validation.errors ?? []).length &&
                      planContent.validation.warnings.length > 0 && (
                      <label className="cf-ack">
                        <input
                          type="checkbox"
                          checked={ackPlanId === plan.id}
                          onChange={(e) => setAckPlanId(e.target.checked ? plan.id : null)}
                          disabled={!canDirect}
                        />
                        I have reviewed these {planContent.validation.warnings.length} warning(s) and accept them.
                      </label>
                    )}
                    {planContent.approval?.acknowledged_at && (
                      <p className="cf-muted-note">
                        Approved with {planContent.approval.warnings_acknowledged.length} acknowledged warning(s) on{" "}
                        {new Date(planContent.approval.acknowledged_at).toLocaleString()}.
                      </p>
                    )}

                    <h4>Scenes</h4>
                    <div className="cf-scene-table">
                      {planContent.scenes.map((scene) => (
                        <div key={scene.number} className="cf-scene-row">
                          <span className="cf-scene-num">{scene.number}</span>
                          <div>
                            <strong>{scene.title}</strong>
                            <small>{scene.setting} · {scene.characters.join(", ") || "no characters"}</small>
                            <p>{scene.purpose}</p>
                            {scene.visual_notes && <small>Visual: {scene.visual_notes}</small>}
                            {scene.audio_notes && <small>Audio: {scene.audio_notes}</small>}
                          </div>
                          <span className="cf-scene-dur">{seconds(scene.duration_seconds)}</span>
                        </div>
                      ))}
                    </div>

                    <div className="cf-plan-columns">
                      <div>
                        <h4>Characters</h4>
                        <ul>{planContent.characters.map((c) => <li key={c.name}><strong>{c.name}</strong> — {c.role}. {c.description}</li>)}</ul>
                      </div>
                      <div>
                        <h4>Locations</h4>
                        <ul>{planContent.locations.map((l) => <li key={l.name}><strong>{l.name}</strong> — {l.description}</li>)}</ul>
                      </div>
                    </div>

                    <h4>Audio</h4>
                    <p className="cf-muted">
                      Narration: {planContent.audio.narration_style || "—"} · Music: {planContent.audio.music_direction || "—"}
                    </p>

                    {planContent.stage_plan.length > 0 && (
                      <>
                        <h4>Stage-by-stage</h4>
                        <ul className="cf-stage-plan">
                          {planContent.stage_plan.map((s) => (
                            <li key={s.stage_key}>
                              <strong>{s.stage_key.replaceAll("_", " ")}</strong>: {s.objective}
                              {s.deliverables.length > 0 && <small> Deliverables: {s.deliverables.join("; ")}</small>}
                            </li>
                          ))}
                        </ul>
                      </>
                    )}

                    {planContent.risks.length > 0 && (
                      <>
                        <h4>Risks</h4>
                        <ul className="cf-risks">{planContent.risks.map((r, i) => <li key={i}>{r}</li>)}</ul>
                      </>
                    )}
                  </div>
                )}
              </section>

              {state.history.length > 0 && (
                <details className="cf-dir-history">
                  <summary>History ({state.history.length})</summary>
                  <ul>
                    {state.history.map((h) => (
                      <li key={h.id}>
                        {h.kind === "concepts" ? "Concepts" : "Plan"} v{h.version} · {h.status} · brief v{h.brief_version} ·{" "}
                        {h.model_id} · {new Date(h.created_at).toLocaleString()}
                      </li>
                    ))}
                  </ul>
                </details>
              )}
            </div>
          )}
        </>
      )}

      {panel?.kind === "view" && <ConceptViewer version={panel.version} onClose={() => setPanel(null)} />}
      {panel?.kind === "edit" && panelItem?.current && concepts && (
        <ConceptEditor
          version={panelItem.current}
          busy={busy}
          error={panelError}
          onClose={() => setPanel(null)}
          onSave={(content, summary) => panelAct(() =>
            api.editConcept(effectiveId!, concepts.id, panelItem.concept_id, content, summary, panelItem.current!.id))}
        />
      )}
      {panel?.kind === "refine" && panelItem?.current && concepts && (
        <RefinePanel
          version={panelItem.current}
          busy={busy}
          error={panelError}
          onClose={() => setPanel(null)}
          onSubmit={(instruction) => panelAct(() =>
            api.refineConcept(effectiveId!, concepts.id, panelItem.concept_id, instruction))}
        />
      )}
      {panel?.kind === "review" && panelItem?.current && panelItem.proposal && concepts && (
        <ProposalReview
          current={panelItem.current}
          proposal={panelItem.proposal}
          busy={busy || !canEditConcepts}
          onClose={() => setPanel(null)}
          onDecide={(accept) => panelAct(() =>
            api.decideConceptRevision(effectiveId!, concepts.id, panelItem.proposal!.id, accept))}
        />
      )}
      {panel?.kind === "history" && panelItem && concepts && (
        <VersionHistory
          item={panelItem}
          canEdit={canEditConcepts}
          canApprove={canEditConcepts}
          busy={busy}
          onClose={() => setPanel(null)}
          onView={(v) => setPanel({ kind: "view", version: v })}
          onRestore={(v) => panelAct(() => api.restoreConceptVersion(effectiveId!, concepts.id, v.id), false)}
          onApprove={(v) => panelAct(() => api.selectConcept(effectiveId!, concepts.id, v.concept_id, v.id), false)}
          onDuplicate={(v) => panelAct(() => api.duplicateConcept(effectiveId!, concepts.id, v.id))}
        />
      )}
      {panel && panel.kind !== "view" && panelError && panel.kind === "history" && (
        <div className="cf-alert cf-cv-float-error" role="alert"><span>{panelError}</span></div>
      )}
    </div>
  );
}
