import { useEffect, useMemo, useState } from "react";
import {
  ArrowLeft,
  ArrowRight,
  BookOpen,
  CheckCircle2,
  Circle,
  Clock3,
  Crosshair,
  ExternalLink,
  GraduationCap,
  Maximize2,
  Minimize2,
  ListTree,
  Play,
  RotateCcw,
  Route,
  Search,
  ShieldCheck,
  X,
} from "lucide-react";

import type { Project, WorkflowSummary } from "../types";
import {
  LESSONS,
  LIFECYCLE,
  NAV_LABELS,
  TOTAL_MINUTES,
  TUTORIAL,
  findLesson,
  lessonForPage,
  lessonsInGroup,
  searchTutorial,
} from "./lessons";
import { MermaidDiagram, TutorialChartView } from "./TutorialVisuals";
import { clearProgress, loadProgress, saveProgress, type TutorialProgress } from "./progress";
import Spotlight from "./Spotlight";

type View = "home" | "lesson" | "browse" | "lifecycle" | "search";
/** guided: position is saved and resumed; browse: reading only, progress untouched. */
type Mode = "guided" | "browse";

type Props = {
  activePage: string;
  workflows: WorkflowSummary[];
  projects: Project[];
  onClose: () => void;
  onNavigate: (page: string) => void;
  onOpenProject: (project: Project) => void;
};

const STANDARD_WORKFLOW_ORDER = [
  "ai_filmmaking", "corporate_films", "creative_storytelling", "documentaries",
  "education_training", "industrial_safety_lfi", "marketing_promotional", "product_explainer",
];

export default function TutorialPanel({ activePage, workflows, projects, onClose, onNavigate, onOpenProject }: Props) {
  const [progress, setProgress] = useState<TutorialProgress>(() => loadProgress());
  const [view, setView] = useState<View>("home");
  const [mode, setMode] = useState<Mode>("guided");
  const [lessonId, setLessonId] = useState<string>(LESSONS[0].id);
  const [step, setStep] = useState(0);
  const [query, setQuery] = useState("");
  const [spotlight, setSpotlight] = useState(false);
  const [confirmReset, setConfirmReset] = useState(false);
  const [wide, setWide] = useState(false);

  const lesson = findLesson(lessonId) ?? LESSONS[0];
  const lessonIndex = LESSONS.indexOf(lesson);
  const current = lesson.steps[Math.min(step, lesson.steps.length - 1)];
  const doneCount = LESSONS.filter((l) => progress.completed.includes(l.id)).length;
  const allDone = doneCount === LESSONS.length;
  const resumeLesson = findLesson(progress.lesson);
  const hits = useMemo(() => searchTutorial(query), [query]);
  const practice = projects.find((p) => p.title.trim().toLowerCase() === TUTORIAL.example.project.toLowerCase());
  const pageLesson = lessonForPage(activePage);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      if (spotlight) setSpotlight(false);
      else onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [spotlight, onClose]);

  const persist = (next: TutorialProgress) => setProgress(saveProgress(next));

  const openLesson = (id: string, atStep: number, how: Mode) => {
    const target = findLesson(id);
    if (!target) return;
    const s = Math.max(0, Math.min(atStep, target.steps.length - 1));
    setLessonId(id);
    setStep(s);
    setMode(how);
    setSpotlight(false);
    setView("lesson");
    if (how === "guided") persist({ ...progress, lesson: id, step: s });
  };

  const goStep = (s: number) => {
    setStep(s);
    setSpotlight(false);
    if (mode === "guided") persist({ ...progress, lesson: lesson.id, step: s });
  };

  const setComplete = (id: string, done: boolean) => {
    const completed = done
      ? Array.from(new Set([...progress.completed, id]))
      : progress.completed.filter((x) => x !== id);
    persist({ ...progress, completed });
  };

  const finishLesson = () => {
    const completed = Array.from(new Set([...progress.completed, lesson.id]));
    const nextLesson = LESSONS[lessonIndex + 1];
    if (mode === "guided" && nextLesson) {
      setProgress(saveProgress({ ...progress, completed, lesson: nextLesson.id, step: 0 }));
      setLessonId(nextLesson.id);
      setStep(0);
      setSpotlight(false);
    } else {
      setProgress(saveProgress({ ...progress, completed }));
      setSpotlight(false);
      setView("home");
    }
  };

  const restart = () => {
    setConfirmReset(false);
    openLesson(LESSONS[0].id, 0, "guided");
  };

  const reset = () => {
    setProgress(clearProgress());
    setConfirmReset(false);
    setView("home");
  };

  const nextLabel = step < lesson.steps.length - 1
    ? lesson.steps[step + 1].title
    : LESSONS[lessonIndex + 1] ? `Next lesson: ${LESSONS[lessonIndex + 1].title}` : "You have finished the tutorial.";

  return (
    <>
      <aside className={`cf-tut-panel ${wide ? "wide" : ""}`} role="dialog" aria-modal="false" aria-label="Help & Tutorial" data-testid="tutorial-panel">
        <header className="cf-tut-head">
          <div className="cf-tut-head-title">
            <GraduationCap size={18} />
            <strong>Help &amp; Tutorial</strong>
          </div>
          <small className="cf-tut-version" data-testid="tutorial-version">for CineForge AI Studio {TUTORIAL.app_version}</small>
          <button className="icon-button" aria-label={wide ? "Narrow tutorial" : "Widen tutorial"} title={wide ? "Narrow" : "Widen for diagrams"}
            onClick={() => setWide((v) => !v)}>{wide ? <Minimize2 size={16} /> : <Maximize2 size={16} />}</button>
          <button className="icon-button" aria-label="Close tutorial" onClick={onClose}><X size={17} /></button>
        </header>

        <nav className="cf-tut-tabs" aria-label="Tutorial sections">
          <button className={view === "home" ? "active" : ""} onClick={() => setView("home")}><GraduationCap size={14} /> Home</button>
          <button className={view === "browse" ? "active" : ""} onClick={() => setView("browse")}><ListTree size={14} /> Modules</button>
          <button className={view === "lifecycle" ? "active" : ""} onClick={() => setView("lifecycle")}><Route size={14} /> Lifecycle</button>
          <button className={view === "search" ? "active" : ""} onClick={() => setView("search")}><Search size={14} /> Search</button>
        </nav>

        <div className="cf-tut-progress" aria-label="Tutorial progress">
          <div className="cf-tut-bar"><span style={{ width: `${Math.round((doneCount / LESSONS.length) * 100)}%` }} /></div>
          <small data-testid="tutorial-progress-text">
            {allDone ? "Tutorial complete" : `${doneCount} of ${LESSONS.length} lessons complete`} · about {TOTAL_MINUTES} min in total
          </small>
        </div>

        <div className="cf-tut-body">
          {view === "home" && (
            <div className="cf-tut-home">
              <h2>Learn CineForge by making one film</h2>
              <p>
                You will produce <strong>{TUTORIAL.example.project}</strong> with the {TUTORIAL.example.workflow} workflow:
                {" "}{TUTORIAL.example.concept.charAt(0).toLowerCase() + TUTORIAL.example.concept.slice(1)}
              </p>
              <div className="cf-tut-actions">
                {resumeLesson && (
                  <button className="primary-button" onClick={() => openLesson(resumeLesson.id, progress.step, "guided")}>
                    <Play size={15} /> Continue: {resumeLesson.title}
                  </button>
                )}
                <button className={resumeLesson ? "cf-stage-btn" : "primary-button"} onClick={() => openLesson(LESSONS[0].id, 0, "guided")}>
                  <Play size={15} /> Start from the beginning
                </button>
                <button className="cf-stage-btn" onClick={() => setView("browse")}><ListTree size={14} /> Browse modules</button>
                <button className="cf-stage-btn" onClick={() => setView("lifecycle")}><Route size={14} /> Full project lifecycle</button>
                <button className="cf-stage-btn" onClick={() => setView("search")}><Search size={14} /> Search help</button>
              </div>

              <div className="cf-tut-card" data-testid="tutorial-path">
                <strong>Recommended learning path</strong>
                <ol className="cf-tut-groups">
                  {TUTORIAL.groups.map((g) => {
                    const ls = lessonsInGroup(g.id);
                    const done = ls.filter((l) => progress.completed.includes(l.id)).length;
                    return (
                      <li key={g.id}>
                        <button onClick={() => openLesson(ls[0].id, 0, "browse")}>
                          <span><strong>{g.title}</strong><small>{g.description}</small></span>
                          <small>{done}/{ls.length} · {ls.reduce((m, l) => m + l.minutes, 0)} min</small>
                        </button>
                      </li>
                    );
                  })}
                </ol>
              </div>

              {pageLesson && (
                <div className="cf-tut-card">
                  <strong>On this screen: {NAV_LABELS[pageLesson.nav ?? ""] ?? pageLesson.title}</strong>
                  <p>{pageLesson.purpose}</p>
                  <button className="cf-stage-btn" onClick={() => openLesson(pageLesson.id, 0, "browse")}>
                    <BookOpen size={14} /> Read this module's lesson
                  </button>
                </div>
              )}

              <div className="cf-tut-card" data-testid="tutorial-practice">
                <strong>Practice project</strong>
                {practice ? (
                  <>
                    <p>
                      "{practice.title}" is in your workspace. It is an ordinary project: you can archive it any time in
                      Production → Archive (nothing is deleted).
                    </p>
                    <button className="cf-stage-btn" onClick={() => onOpenProject(practice)}><BookOpen size={14} /> Open "{practice.title}"</button>
                  </>
                ) : (
                  <>
                    <p>
                      The tutorial never creates or changes projects by itself. When you are ready, create the practice
                      project yourself: Workflow Library → Creative Storytelling → Start project, title "{TUTORIAL.example.project}".
                      It stays an ordinary project you can archive later in Production.
                    </p>
                    <button className="cf-stage-btn" onClick={() => openLesson("workflows", 3, "browse")}>Show me how</button>
                  </>
                )}
              </div>

              <div className="cf-tut-reset">
                {confirmReset ? (
                  <>
                    <span>Clear all lesson completion and your saved position? Projects are not affected.</span>
                    <button className="cf-stage-btn danger" onClick={reset}>Reset progress</button>
                    <button className="cf-stage-btn" onClick={() => setConfirmReset(false)}>Cancel</button>
                  </>
                ) : (
                  <>
                    <button className="cf-tut-link" onClick={restart}><RotateCcw size={13} /> Restart the tutorial</button>
                    <button className="cf-tut-link" onClick={() => setConfirmReset(true)}>Reset progress…</button>
                  </>
                )}
              </div>
              <p className="cf-tut-fine">
                Progress is saved on this computer only, separately from your projects. Opening the tutorial never changes
                the screen you are working on.
              </p>
            </div>
          )}

          {view === "browse" && (
            <div>
              <p className="cf-tut-fine">Reading a lesson from here does not change your saved position.</p>
              {TUTORIAL.groups.map((g) => (
                <section key={g.id} className="cf-tut-group" data-testid={`tutorial-group-${g.id}`}>
                  <h3 className="cf-tut-sub">{g.title}</h3>
                  <ol className="cf-tut-list">
                    {lessonsInGroup(g.id).map((l) => (
                      <li key={l.id}>
                        <button onClick={() => openLesson(l.id, 0, "browse")} data-testid={`tutorial-lesson-${l.id}`}>
                          {progress.completed.includes(l.id)
                            ? <CheckCircle2 size={15} className="cf-tut-done" aria-label="Completed" />
                            : <Circle size={15} aria-label="Not completed" />}
                          <span className="cf-tut-num">{l.number}</span>
                          <span className="cf-tut-ltitle">{l.title}</span>
                          <small><Clock3 size={11} /> {l.minutes} min</small>
                        </button>
                      </li>
                    ))}
                  </ol>
                </section>
              ))}
            </div>
          )}

          {view === "lifecycle" && (
            <LifecycleView onOpen={(page) => {
              const l = page ? lessonForPage(page) : findLesson("lifecycle");
              if (l) openLesson(l.id, 0, "browse");
            }} />
          )}

          {view === "search" && (
            <div>
              <input
                className="cf-tut-search"
                aria-label="Search the tutorial"
                placeholder="e.g. How do I render a film?"
                value={query}
                autoFocus
                onChange={(e) => setQuery(e.target.value)}
              />
              {!query.trim() && (
                <>
                  <h3 className="cf-tut-sub">Quick reference</h3>
                  <ul className="cf-tut-hits">
                    {TUTORIAL.faq.map((f) => (
                      <li key={f.q}><button onClick={() => openLesson(f.lesson, f.step, "browse")}>{f.q}</button></li>
                    ))}
                  </ul>
                </>
              )}
              {query.trim() && hits.length === 0 && <p className="cf-tut-fine">No lesson matches "{query}". Try other words, or browse the modules.</p>}
              {hits.length > 0 && (
                <ul className="cf-tut-hits" data-testid="tutorial-search-results">
                  {hits.map((h) => (
                    <li key={h.key}>
                      <button onClick={() => openLesson(h.lesson.id, h.step, "browse")}>
                        <strong>{h.title}</strong>
                        {h.kind === "step" && <small>{h.snippet}</small>}
                        {h.kind === "faq" && <small>Lesson {h.lesson.number}: {h.lesson.title}</small>}
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}

          {view === "lesson" && (
            <div className="cf-tut-lesson" data-testid="tutorial-lesson">
              <div className="cf-tut-lmeta">
                <span>Lesson {lesson.number} of {LESSONS.length - 1}</span>
                <span><Clock3 size={12} /> about {lesson.minutes} min</span>
                <span className={`cf-tut-mode ${mode}`}>{mode === "guided" ? "Guided — position saved" : "Browsing — progress unchanged"}</span>
              </div>
              <h2>{lesson.title}</h2>
              {step === 0 && <p className="cf-tut-purpose">{lesson.purpose}</p>}

              <div className="cf-tut-steps" aria-label="Lesson steps">
                {lesson.steps.map((s, i) => (
                  <button
                    key={s.title}
                    className={i === step ? "active" : i < step ? "seen" : ""}
                    aria-label={`Step ${i + 1}: ${s.title}`}
                    aria-current={i === step ? "step" : undefined}
                    onClick={() => goStep(i)}
                  >{i + 1}</button>
                ))}
              </div>

              <h3 data-testid="tutorial-step-title">Step {step + 1} of {lesson.steps.length}: {current.title}</h3>
              {current.body.map((p) => <p key={p}>{p}</p>)}

              {current.workflowTable && <WorkflowTable workflows={workflows} />}
              {current.lifecycleList && <LifecycleView compact onOpen={(page) => {
                const l = page ? lessonForPage(page) : undefined;
                if (l) openLesson(l.id, 0, "browse");
              }} />}
              {current.diagram && TUTORIAL.diagrams[current.diagram] && (
                <MermaidDiagram key={`${lesson.id}-${step}-d`} id={current.diagram} diagram={TUTORIAL.diagrams[current.diagram]} />
              )}
              {current.chart && TUTORIAL.charts[current.chart] && (
                <TutorialChartView key={`${lesson.id}-${step}-c`} id={current.chart} chart={TUTORIAL.charts[current.chart]} />
              )}

              {current.example && (
                <div className="cf-tut-example">
                  <strong>In "{TUTORIAL.example.project}"</strong>
                  {current.example.map((e) => <p key={e}>{e}</p>)}
                </div>
              )}
              {current.check && (
                <div className="cf-tut-check"><CheckCircle2 size={14} /> <span><strong>You should see:</strong> {current.check}</span></div>
              )}

              <div className="cf-tut-tools">
                {current.target && (
                  <button className="cf-stage-btn" onClick={() => setSpotlight(true)}><Crosshair size={14} /> Show me</button>
                )}
                {(current.links ?? []).filter((l) => l.page !== activePage).map((l) => (
                  <button key={l.page} className="cf-stage-btn" title="Switches the main screen. Save any open edit first."
                    onClick={() => onNavigate(l.page)}><ExternalLink size={13} /> {l.label}</button>
                ))}
                {(current.see ?? []).map((id) => findLesson(id)).filter(Boolean).map((l) => (
                  <button key={l!.id} className="cf-stage-btn" onClick={() => openLesson(l!.id, 0, "browse")}>
                    <BookOpen size={13} /> Read: {l!.title}
                  </button>
                ))}
                {lesson.nav && lesson.nav !== activePage && !(current.links ?? []).some((l) => l.page === lesson.nav) && (
                  <button
                    className="cf-stage-btn"
                    title="Switches the main screen. Save any open edit first."
                    onClick={() => onNavigate(lesson.nav!)}
                  >Open {NAV_LABELS[lesson.nav] ?? lesson.title}</button>
                )}
                {lesson.nav && lesson.nav === activePage && <span className="cf-tut-here">You are on this module</span>}
                <label className="cf-tut-mark">
                  <input
                    type="checkbox"
                    checked={progress.completed.includes(lesson.id)}
                    onChange={(e) => setComplete(lesson.id, e.target.checked)}
                  /> Lesson complete
                </label>
              </div>

              <footer className="cf-tut-nav">
                <button
                  className="cf-stage-btn"
                  disabled={step === 0 && lessonIndex === 0}
                  onClick={() => {
                    if (step > 0) goStep(step - 1);
                    else {
                      const prev = LESSONS[lessonIndex - 1];
                      openLesson(prev.id, prev.steps.length - 1, mode);
                    }
                  }}
                ><ArrowLeft size={14} /> Previous</button>
                {step < lesson.steps.length - 1 ? (
                  <button className="primary-button" onClick={() => goStep(step + 1)}>Next <ArrowRight size={14} /></button>
                ) : (
                  <button className="primary-button" onClick={finishLesson}>
                    <CheckCircle2 size={14} /> {mode === "guided" && LESSONS[lessonIndex + 1] ? "Complete and continue" : "Complete lesson"}
                  </button>
                )}
              </footer>
            </div>
          )}
        </div>
      </aside>

      {spotlight && view === "lesson" && current.target && (
        <Spotlight
          target={current.target}
          what={`${current.title}. ${current.body[0]}`}
          why={lesson.purpose}
          next={nextLabel}
          moduleLabel={lesson.nav ? NAV_LABELS[lesson.nav] : undefined}
          onOpenModule={lesson.nav && lesson.nav !== activePage ? () => onNavigate(lesson.nav!) : undefined}
          onExit={() => setSpotlight(false)}
        />
      )}
    </>
  );
}

function WorkflowTable({ workflows }: { workflows: WorkflowSummary[] }) {
  const guidance = TUTORIAL.workflow_guidance;
  const rows = workflows.length
    ? [...workflows].sort((a, b) => STANDARD_WORKFLOW_ORDER.indexOf(a.id) - STANDARD_WORKFLOW_ORDER.indexOf(b.id))
    : null;
  return (
    <div className="cf-tut-wf" data-testid="tutorial-workflow-table">
      {rows ? rows.map((w) => (
        <div key={w.id} className={`cf-tut-wf-row ${w.id === TUTORIAL.example.workflow_id ? "example" : ""}`}>
          <div className="cf-tut-wf-name">
            <strong>{w.name}</strong>
            <small>{w.category} · {w.stage_count} stages{w.required_inputs.length ? ` · needs ${w.required_inputs.join(", ").replace(/_/g, " ")}` : ""}</small>
          </div>
          {guidance[w.id] ? (
            <ul>
              <li><strong>Choose when:</strong> {guidance[w.id].choose}</li>
              <li><ShieldCheck size={12} /> <strong>Rules:</strong> {guidance[w.id].special}</li>
              <li><strong>Result:</strong> {guidance[w.id].output}</li>
            </ul>
          ) : <p>{w.description}</p>}
        </div>
      )) : (
        Object.entries(guidance).map(([id, g]) => (
          <div key={id} className="cf-tut-wf-row">
            <div className="cf-tut-wf-name"><strong>{id.replace(/_/g, " ")}</strong></div>
            <ul><li><strong>Choose when:</strong> {g.choose}</li><li><strong>Rules:</strong> {g.special}</li></ul>
          </div>
        ))
      )}
    </div>
  );
}

function LifecycleView({ onOpen, compact }: { onOpen: (page: string | null) => void; compact?: boolean }) {
  return (
    <div className={`cf-tut-life ${compact ? "compact" : ""}`} data-testid="tutorial-lifecycle">
      {!compact && (
        <p className="cf-tut-fine">
          The recommended order for a production. Dashboard and Settings support the whole journey. It is a
          recommendation, not a rule: you can return to any earlier stage, and reopening one marks later started stages
          as needing revision.
        </p>
      )}
      <ol>
        {LIFECYCLE.map((n, i) => (
          <li key={n.label}>
            <button onClick={() => onOpen(n.page)} disabled={!n.page && compact}>
              <span className="cf-tut-num">{i + 1}</span>
              <span><strong>{n.label}</strong><small>{n.note}</small></span>
            </button>
          </li>
        ))}
      </ol>
      {!compact && (
        <div className="cf-tut-card">
          <strong>Approval gates in Creative Storytelling</strong>
          <p>Creative brief → Story development → Screenplay → Storyboard &amp; shot plan → Quality review. Each needs a
            person to Submit for review and Approve in the project's Pipeline; the studios add their own approvals of the
            work itself (plan, screenplay, storyboard, images, clips, takes, mix, timeline, final film).</p>
          <button className="cf-stage-btn" onClick={() => onOpen(null)}><BookOpen size={14} /> Read the lifecycle lesson</button>
        </div>
      )}
    </div>
  );
}
