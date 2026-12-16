import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  CheckCircle2,
  Download,
  FileText,
  LoaderCircle,
  Lock,
  Pencil,
  Plus,
  RefreshCw,
  Trash2,
  TriangleAlert,
  WandSparkles,
  X,
} from "lucide-react";

import { api } from "../api/client";
import type {
  Project,
  SceneContent,
  ScreenplayElement,
  ScreenplaySceneView,
  ScreenplayState,
} from "../types";
import { takeRequestedProject } from "../navigation";

type Props = {
  projects: Project[];
  projectsLoading: boolean;
  projectsError: string;
  onOpenProject: (project: Project) => void;
};

function isBusy(state: ScreenplayState | null) {
  const sp = state?.screenplay;
  return !!sp && (sp.generation_status === "generating" ||
    sp.scenes.some((s) => s.status === "pending" || s.status === "generating"));
}

function pollWhileBusy(
  projectId: number,
  timer: { current: number | undefined },
  onState: (s: ScreenplayState) => void,
  onError: (m: string) => void,
) {
  window.clearTimeout(timer.current);
  timer.current = window.setTimeout(async () => {
    try {
      const next = await api.screenplayState(projectId);
      onState(next);
      if (isBusy(next)) pollWhileBusy(projectId, timer, onState, onError);
    } catch (err) {
      onError(err instanceof Error ? err.message : "Lost connection to the backend.");
    }
  }, 2500);
}

function seconds(value: number | null | undefined) {
  if (value == null) return "—";
  const m = Math.floor(value / 60);
  const s = value % 60;
  return m ? `${m}m ${String(s).padStart(2, "0")}s` : `${s}s`;
}

/* ---------------------------------------------------------------- scene views */

function SceneText({ content }: { content: SceneContent }) {
  return (
    <div className="cf-script">
      <p className="cf-script-heading">{content.heading}</p>
      {content.elements.map((e, i) => {
        if (e.type === "action") return <p key={i} className="cf-script-action">{e.text}</p>;
        if (e.type === "transition") return <p key={i} className="cf-script-transition">{e.text.toUpperCase()}</p>;
        return (
          <div key={i} className="cf-script-speech">
            <p className="cf-script-character">
              {(e.character ?? "NARRATOR").toUpperCase()}
              {e.type === "narration" ? " (V.O.)" : ""}
            </p>
            {e.parenthetical && <p className="cf-script-paren">({e.parenthetical})</p>}
            <p className="cf-script-dialogue">{e.text}</p>
          </div>
        );
      })}
    </div>
  );
}

function SceneEditor({
  initial,
  onCancel,
  onSave,
  saving,
}: {
  initial: SceneContent;
  onCancel: () => void;
  onSave: (content: SceneContent) => void;
  saving: boolean;
}) {
  const [heading, setHeading] = useState(initial.heading);
  const [elements, setElements] = useState<ScreenplayElement[]>(initial.elements.map((e) => ({ ...e })));

  function update(index: number, patch: Partial<ScreenplayElement>) {
    setElements((list) => list.map((e, i) => (i === index ? { ...e, ...patch } : e)));
  }

  return (
    <div className="cf-scene-editor">
      <label>Heading</label>
      <input value={heading} onChange={(e) => setHeading(e.target.value)} placeholder="INT. LOCATION - NIGHT" />
      {elements.map((element, index) => (
        <div key={index} className="cf-element-row">
          <select
            value={element.type}
            onChange={(e) => update(index, { type: e.target.value as ScreenplayElement["type"] })}
          >
            <option value="action">Action</option>
            <option value="dialogue">Dialogue</option>
            <option value="narration">Narration</option>
            <option value="transition">Transition</option>
          </select>
          {(element.type === "dialogue" || element.type === "narration") && (
            <input
              className="cf-element-character"
              value={element.character ?? ""}
              placeholder={element.type === "narration" ? "NARRATOR" : "Character"}
              onChange={(e) => update(index, { character: e.target.value })}
            />
          )}
          {element.type === "dialogue" && (
            <input
              className="cf-element-paren"
              value={element.parenthetical ?? ""}
              placeholder="(parenthetical)"
              onChange={(e) => update(index, { parenthetical: e.target.value })}
            />
          )}
          <textarea rows={2} value={element.text} onChange={(e) => update(index, { text: e.target.value })} />
          <button
            className="icon-button"
            aria-label="Remove element"
            onClick={() => setElements((list) => list.filter((_, i) => i !== index))}
          >
            <Trash2 size={15} />
          </button>
        </div>
      ))}
      <div className="cf-form-actions">
        <button
          className="cf-cancel-button"
          onClick={() => setElements((l) => [...l, { type: "action", character: null, parenthetical: null, text: "" }])}
        >
          <Plus size={14} /> Add element
        </button>
        <button className="cf-cancel-button" onClick={onCancel} disabled={saving}>Cancel</button>
        <button
          className="primary-button"
          disabled={saving}
          onClick={() =>
            onSave({
              heading,
              elements: elements.map((e) => ({
                ...e,
                character: e.character?.trim() || null,
                parenthetical: e.parenthetical?.trim() || null,
              })),
            })
          }
        >
          {saving ? <LoaderCircle className="cf-spinner" size={15} /> : <CheckCircle2 size={15} />} Save scene
        </button>
      </div>
    </div>
  );
}

function SceneCard({
  scene,
  editable,
  busy,
  onRevise,
  onSave,
}: {
  scene: ScreenplaySceneView;
  editable: boolean;
  busy: boolean;
  onRevise: (notes: string) => Promise<void>;
  onSave: (content: SceneContent) => Promise<void>;
}) {
  const [mode, setMode] = useState<"view" | "revise" | "edit">("view");
  const [notes, setNotes] = useState("");
  const [saving, setSaving] = useState(false);
  const working = scene.status === "pending" || scene.status === "generating";

  return (
    <article className={`cf-sp-scene ${scene.status}`}>
      <header>
        <div>
          <span className="cf-scene-num">{scene.number}</span>
          <strong>{scene.title}</strong>
          <small>{scene.purpose}</small>
        </div>
        <div className="cf-sp-scene-meta">
          <span>plan {seconds(scene.planned_seconds)}</span>
          {scene.checks.estimated_seconds != null && <span>est. {seconds(scene.checks.estimated_seconds)}</span>}
          {scene.revision > 0 && <span>rev {scene.revision}{scene.edited_by === "user" ? " · edited" : ""}</span>}
        </div>
      </header>

      {working && (
        <div className="cf-dir-job"><LoaderCircle className="cf-spinner" size={16} />
          {scene.status === "pending" ? "Waiting to be written…" : "Writing this scene…"}
        </div>
      )}
      {scene.error && <div className={scene.status === "failed" ? "cf-stage-error" : "cf-dir-notice small warn"}>{scene.error}</div>}

      {scene.checks.errors.length > 0 && (
        <ul className="cf-plan-errors">{scene.checks.errors.map((e, i) => <li key={i}><TriangleAlert size={13} /> {e}</li>)}</ul>
      )}
      {scene.checks.warnings.length > 0 && (
        <ul className="cf-plan-warnings">{scene.checks.warnings.map((w, i) => <li key={i}><TriangleAlert size={13} /> {w}</li>)}</ul>
      )}

      {mode === "edit" && scene.content ? (
        <SceneEditor
          initial={scene.content}
          saving={saving}
          onCancel={() => setMode("view")}
          onSave={async (content) => {
            setSaving(true);
            try {
              await onSave(content);
              setMode("view");
            } finally {
              setSaving(false);
            }
          }}
        />
      ) : (
        scene.content && <SceneText content={scene.content} />
      )}

      {mode === "revise" && (
        <div className="cf-revise">
          <textarea
            rows={2}
            value={notes}
            maxLength={2000}
            placeholder="What should change? e.g. 'Less dialogue, end on the beam going dark.'"
            onChange={(e) => setNotes(e.target.value)}
          />
          <div className="cf-form-actions">
            <button className="cf-cancel-button" onClick={() => setMode("view")}><X size={14} /> Cancel</button>
            <button
              className="primary-button"
              disabled={!notes.trim() || busy}
              onClick={async () => {
                await onRevise(notes);
                setNotes("");
                setMode("view");
              }}
            >
              <WandSparkles size={15} /> Rewrite scene
            </button>
          </div>
        </div>
      )}

      {editable && mode === "view" && scene.status === "ready" && (
        <div className="cf-sp-actions">
          <button className="cf-stage-btn" disabled={busy} onClick={() => setMode("revise")}>
            <WandSparkles size={13} /> Revise with notes
          </button>
          <button className="cf-stage-btn" disabled={busy} onClick={() => setMode("edit")}>
            <Pencil size={13} /> Edit
          </button>
          {scene.history_count > 0 && <small>{scene.history_count} earlier version(s) kept</small>}
        </div>
      )}
    </article>
  );
}

/* ---------------------------------------------------------------- page */

export default function ScreenplayStudio({ projects, projectsLoading, projectsError, onOpenProject }: Props) {
  const active = useMemo(() => projects.filter((p) => !p.archived_at), [projects]);
  const [projectId, setProjectId] = useState<number | null>(() => takeRequestedProject("screenplay"));
  const effectiveId = projectId ?? active[0]?.id ?? null;
  const project = active.find((p) => p.id === effectiveId) ?? null;

  const [state, setState] = useState<ScreenplayState | null>(null);
  const [error, setError] = useState("");
  const [busyAction, setBusyAction] = useState(false);
  const [ack, setAck] = useState<number | null>(null);
  const timer = useRef<number | undefined>(undefined);

  const refresh = useCallback(async (id: number) => {
    const next = await api.screenplayState(id);
    setState(next);
    if (isBusy(next)) pollWhileBusy(id, timer, setState, setError);
  }, []);

  useEffect(() => {
    if (effectiveId === null) return;
    let cancelled = false;
    api
      .screenplayState(effectiveId)
      .then((next) => {
        if (cancelled) return;
        setState(next);
        setError("");
        if (isBusy(next)) pollWhileBusy(effectiveId, timer, setState, setError);
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof Error ? err.message : "Unable to load the screenplay.");
      });
    const pending = timer;
    return () => {
      cancelled = true;
      window.clearTimeout(pending.current);
    };
  }, [effectiveId]);

  async function act(action: () => Promise<unknown>) {
    if (effectiveId === null) return;
    setBusyAction(true);
    setError("");
    try {
      await action();
      await refresh(effectiveId);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Action failed.");
    } finally {
      setBusyAction(false);
    }
  }

  const sp = state?.screenplay ?? null;
  const writing = isBusy(state);
  const editable = !!sp && sp.status === "draft" && !state?.locked && !writing && sp.current;
  const canGenerate = !!state?.plan && !state.locked && !writing;
  const failed = sp?.scenes.filter((s) => s.status === "failed").length ?? 0;
  const ready = sp?.scenes.filter((s) => s.status === "ready").length ?? 0;

  return (
    <section className="content">
      <div className="welcome-row">
        <div>
          <div className="eyebrow"><FileText size={15} /> SCREENPLAY STUDIO</div>
          <h1>Screenplay <span>Studio</span></h1>
          <p>Scene-by-scene screenplays written from the approved production plan. Revise, edit, approve, export.</p>
        </div>
      </div>

      {projectsError ? (
        <div className="cf-alert" role="alert"><span>{projectsError}</span></div>
      ) : projectsLoading && active.length === 0 ? (
        <div className="cf-empty-state"><LoaderCircle className="cf-spinner" size={25} /></div>
      ) : active.length === 0 ? (
        <div className="cf-empty-state"><h3>No projects yet</h3></div>
      ) : (
        <>
          <div className="cf-toolbar">
            <select value={effectiveId ?? ""} onChange={(e) => { setState(null); setProjectId(Number(e.target.value)); }}>
              {active.map((p) => <option key={p.id} value={p.id}>{p.title} · {p.workflow_name}</option>)}
            </select>
            {project && <button className="text-button" onClick={() => onOpenProject(project)}>Open project</button>}
          </div>

          {error && <div className="cf-alert" role="alert"><span>{error}</span></div>}

          {!state ? (
            <div className="cf-empty-state"><LoaderCircle className="cf-spinner" size={25} /></div>
          ) : (
            <div className="cf-dir-steps">
              <section className="cf-dir-step">
                <header>
                  <span className={`cf-step-num ${state.plan ? "done" : ""}`}>1</span>
                  <h2>Approved production plan</h2>
                </header>
                {state.plan ? (
                  <div className="cf-dir-controls">
                    <span className="cf-muted"><strong>{state.plan.title}</strong> · {state.plan.scene_count} scenes</span>
                    <button
                      className="primary-button"
                      disabled={!canGenerate || busyAction}
                      data-tutorial="screenplay-write"
                      onClick={() => act(() => api.generateScreenplay(effectiveId!))}
                    >
                      <WandSparkles size={16} /> {sp ? "Write a new version" : "Write screenplay"}
                    </button>
                  </div>
                ) : (
                  <p className="cf-muted-note">
                    Approve a production plan in the AI Director first.
                    {state.workflow_name === "Industrial Safety LFI" &&
                      " For LFI, this follows evidence verification (Sprint 9)."}
                  </p>
                )}
              </section>

              {state.locked && (
                <div className="cf-dir-notice small">
                  <Lock size={16} />
                  <span>The Screenplay stage is in review or approved, so this screenplay is locked. Reopen the stage to change it.</span>
                </div>
              )}

              {sp && (
                <section className="cf-dir-step">
                  <header>
                    <span className={`cf-step-num ${state.approved_id === sp.id ? "done" : ""}`}>2</span>
                    <h2>{sp.title} <small className="cf-muted">v{sp.version}</small></h2>
                  </header>

                  <div className="cf-sp-summary">
                    <span className={`cf-brief-pill ${sp.status === "approved" ? "approved" : ""}`}>
                      {sp.status === "approved" ? <><CheckCircle2 size={12} /> Approved</> : sp.status}
                    </span>
                    <span>{ready}/{sp.scenes.length} scenes written</span>
                    <span>est. {seconds(sp.estimated_seconds)} of {seconds(sp.planned_seconds)} planned</span>
                    {sp.warning_count > 0 && <span className="cf-warn-count">{sp.warning_count} warning(s)</span>}
                    {sp.error_count > 0 && <span className="cf-err-count">{sp.error_count} blocking</span>}
                    {!sp.current && <span className="cf-err-count">Made from an older plan</span>}
                    {ready > 0 && (
                      <a className="cf-stage-btn" href={api.screenplayExportUrl(effectiveId!, sp.id)}>
                        <Download size={13} /> Export .fountain
                      </a>
                    )}
                    {failed > 0 && !writing && sp.status === "draft" && (
                      <button className="cf-stage-btn" disabled={busyAction}
                        onClick={() => act(() => api.regenerateFailed(effectiveId!, sp.id))}>
                        <RefreshCw size={13} /> Retry {failed} failed scene(s)
                      </button>
                    )}
                  </div>

                  {writing && (
                    <div className="cf-dir-job">
                      <LoaderCircle className="cf-spinner" size={18} />
                      <span>Writing scene by scene with the local model ({ready}/{sp.scenes.length} done)…</span>
                    </div>
                  )}

                  <div className="cf-sp-scenes">
                    {sp.scenes.map((scene) => (
                      <SceneCard
                        key={`${sp.id}-${scene.number}-${scene.revision}`}
                        scene={scene}
                        editable={editable}
                        busy={busyAction || writing}
                        onRevise={(notes) => act(() => api.reviseScene(effectiveId!, sp.id, scene.number, notes))}
                        onSave={(content) => act(() => api.editScene(effectiveId!, sp.id, scene.number, content))}
                      />
                    ))}
                  </div>

                  {sp.status === "draft" && sp.current && !writing && (
                    <div className="cf-sp-approve">
                      {sp.warning_count > 0 && (
                        <label className="cf-ack">
                          <input type="checkbox" checked={ack === sp.id}
                            onChange={(e) => setAck(e.target.checked ? sp.id : null)} disabled={state.locked} />
                          I have reviewed the {sp.warning_count} warning(s) above and accept them.
                        </label>
                      )}
                      <button
                        className="primary-button"
                        disabled={
                          state.locked || busyAction || ready !== sp.scenes.length || sp.error_count > 0 ||
                          (sp.warning_count > 0 && ack !== sp.id)
                        }
                        onClick={() => act(() => api.approveScreenplay(effectiveId!, sp.id, ack === sp.id))}
                      >
                        <CheckCircle2 size={16} /> Approve screenplay
                      </button>
                    </div>
                  )}
                  {sp.approval?.acknowledged_at && (
                    <p className="cf-muted-note">
                      Approved with {sp.approval.warnings_acknowledged.length} acknowledged warning(s) on{" "}
                      {new Date(sp.approval.acknowledged_at).toLocaleString()}.
                    </p>
                  )}
                </section>
              )}

              {state.history.length > 1 && (
                <details className="cf-dir-history">
                  <summary>Versions ({state.history.length})</summary>
                  <ul>
                    {state.history.map((h) => (
                      <li key={h.id}>v{h.version} · {h.status} · {new Date(h.created_at).toLocaleString()}</li>
                    ))}
                  </ul>
                </details>
              )}
            </div>
          )}
        </>
      )}
    </section>
  );
}
