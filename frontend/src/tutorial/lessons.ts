// Lesson registry for the integrated Help & Tutorial.
//
// The lessons themselves are data (content.json) so they can be edited without touching the UI, and the same file
// generates docs/tutorial/ and docs/diagrams/ (scripts/release/export_tutorial_docs.py). Nothing here talks to the backend:
// the tutorial works offline and never changes project data.
import raw from "./content.json";

export type TutorialStep = {
  title: string;
  body: string[];
  /** How this step looks in the running example, "The Lighthouse at Dawn". */
  example?: string[];
  /** data-tutorial marker of the real control that "Show me" highlights. */
  target?: string;
  /** What the user should see once the step is done. */
  check?: string;
  /** Mermaid diagram (key in content.diagrams) shown below the text. */
  diagram?: string;
  /** Chart of measured data (key in content.charts). */
  chart?: string;
  /** Buttons that switch the main screen to a module (App page ids). */
  links?: { page: string; label: string }[];
  /** Related lessons (ids) to read next. */
  see?: string[];
  /** Show the live table of the eight installed workflows. */
  workflowTable?: boolean;
  /** Show the clickable lifecycle list. */
  lifecycleList?: boolean;
};

export type LessonGroup = "start" | "path" | "pane" | "system" | "trouble" | "design" | "manual";

export type TutorialLesson = {
  id: string;
  group: LessonGroup;
  /** Sidebar page this lesson teaches (App's Page id), or null for overview lessons. */
  nav: string | null;
  number: number;
  title: string;
  minutes: number;
  purpose: string;
  steps: TutorialStep[];
};

export type TutorialDiagram = { title: string; caption: string; source: string };

export type TutorialChart = {
  title: string;
  type: "bar" | "line";
  unit: string;
  conditions: string;
  source: string;
  categories: string[];
  series: { name: string; values: number[] }[];
  max?: number;
};

export type WorkflowGuidance = { choose: string; special: string; output: string };

export type FaqEntry = { q: string; lesson: string; step: number; keywords: string };

export type TutorialContent = {
  schema: number;
  title: string;
  app_version: string;
  groups: { id: LessonGroup; title: string; description: string }[];
  example: {
    project: string;
    workflow: string;
    workflow_id: string;
    concept: string;
    brief: Record<string, string>;
    characters: string;
    note: string;
  };
  modules: TutorialLesson[];
  workflow_guidance: Record<string, WorkflowGuidance>;
  faq: FaqEntry[];
  diagrams: Record<string, TutorialDiagram>;
  charts: Record<string, TutorialChart>;
};

export const TUTORIAL = raw as TutorialContent;
export const LESSONS: TutorialLesson[] = TUTORIAL.modules;
export const TOTAL_MINUTES = LESSONS.reduce((sum, l) => sum + l.minutes, 0);

export function findLesson(id: string | null | undefined): TutorialLesson | undefined {
  return LESSONS.find((l) => l.id === id);
}

/** The left-pane reference lesson of a page (falls back to any lesson about that page). */
export function lessonForPage(page: string): TutorialLesson | undefined {
  return LESSONS.find((l) => l.nav === page && l.group === "pane") ?? LESSONS.find((l) => l.nav === page);
}

export function lessonsInGroup(group: LessonGroup): TutorialLesson[] {
  return LESSONS.filter((l) => l.group === group);
}

/** Sidebar labels, exactly as the navigation shows them. */
export const NAV_LABELS: Record<string, string> = {
  dashboard: "Dashboard",
  workflows: "Workflow Library",
  projects: "My Projects",
  "ai-director": "AI Director",
  screenplay: "Screenplay Studio",
  storyboard: "Storyboards",
  images: "Image Studio",
  video: "Video Studio",
  audio: "Audio Studio",
  voice: "Voice Studio",
  editing: "Editing Studio",
  posters: "Poster & Banner Studio",
  assets: "Asset Library",
  production: "Production",
  lfi: "LFI workspace",
  settings: "Settings",
  theme: "Theme & Colour Palette Studio",   // toolbar, not a page: links open the Theme Studio
};

/** Recommended production order (Dashboard and Settings support the whole journey). */
export const LIFECYCLE: { page: string | null; label: string; note: string }[] = [
  { page: "workflows", label: "Workflow Library", note: "Choose the workflow; start the project" },
  { page: "projects", label: "My Projects", note: "Pipeline and approved creative brief" },
  { page: "ai-director", label: "AI Director", note: "Concepts edited and refined; one version approved; plan approved" },
  { page: "screenplay", label: "Screenplay Studio", note: "Screenplay approved" },
  { page: "storyboard", label: "Storyboards", note: "Identities locked, storyboard approved" },
  { page: "images", label: "Image Studio", note: "One approved frame per shot" },
  { page: "video", label: "Video Studio", note: "Optional clips and lip sync approved" },
  { page: "audio", label: "Audio Studio", note: "Speech approved; mix after the timeline" },
  { page: "voice", label: "Voice Studio", note: "Optional authorised narrator voice (before speech)" },
  { page: "editing", label: "Editing Studio", note: "Timeline approved; final film rendered and approved" },
  { page: "assets", label: "Asset Library", note: "Every file with its provenance" },
  { page: "production", label: "Production", note: "Stages up to date; export package" },
  { page: null, label: "Final film export", note: "Download MP4 and the project package" },
];

export type SearchHit =
  | { kind: "faq"; key: string; title: string; lesson: TutorialLesson; step: number }
  | { kind: "step"; key: string; title: string; lesson: TutorialLesson; step: number; snippet: string };

function words(query: string): string[] {
  return query.toLowerCase().split(/[^\p{L}\p{N}]+/u).filter((w) => w.length > 1);
}

/** Offline search across the quick-reference questions and every lesson step. */
export function searchTutorial(query: string): SearchHit[] {
  const terms = words(query);
  if (!terms.length) return [];
  const score = (text: string) => {
    const hay = text.toLowerCase();
    return terms.reduce((s, t) => s + (hay.includes(t) ? 1 : 0), 0);
  };
  const hits: { hit: SearchHit; score: number }[] = [];
  for (const f of TUTORIAL.faq) {
    const lesson = findLesson(f.lesson);
    if (!lesson) continue;
    const s = score(`${f.q} ${f.keywords}`);
    if (s >= Math.min(2, terms.length)) hits.push({ hit: { kind: "faq", key: `faq:${f.q}`, title: f.q, lesson, step: f.step }, score: s + 1 });
  }
  for (const lesson of LESSONS) {
    lesson.steps.forEach((step, i) => {
      const text = `${lesson.title} ${step.title} ${step.body.join(" ")} ${(step.example ?? []).join(" ")}`;
      const s = score(text);
      if (s >= Math.min(2, terms.length)) {
        const first = step.body.find((b) => terms.some((t) => b.toLowerCase().includes(t))) ?? step.body[0];
        hits.push({ hit: { kind: "step", key: `${lesson.id}:${i}`, title: `${lesson.title} — ${step.title}`, lesson, step: i, snippet: first }, score: s });
      }
    });
  }
  return hits.sort((a, b) => b.score - a.score).slice(0, 20).map((h) => h.hit);
}
