import { act, fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { Project, WorkflowSummary } from "../types";
import { LESSONS, NAV_LABELS, TUTORIAL, findLesson, searchTutorial } from "./lessons";
import { PROGRESS_KEY, loadProgress } from "./progress";
import TutorialPanel from "./TutorialPanel";

vi.mock("mermaid", () => ({
  default: { initialize: vi.fn(), render: vi.fn(async (id: string) => ({ svg: `<svg data-testid="mermaid-svg" id="${id}"></svg>` })) },
}));

// The sidebar, top to bottom ("LFI workspace" appears once an Industrial Safety LFI project exists).
const NAV_ORDER = [
  "dashboard", "projects", "workflows", "ai-director", "screenplay", "storyboard", "images", "video", "audio", "voice",
  "editing", "posters", "assets", "production", "lfi", "settings",
];
const WORKFLOW_IDS = [
  "ai_filmmaking", "corporate_films", "creative_storytelling", "documentaries", "education_training",
  "industrial_safety_lfi", "marketing_promotional", "product_explainer",
];

function wf(id: string, name: string, stages = 11): WorkflowSummary {
  return { id, name, category: "Film", domain: "film", status: "active", version: "1", description: `${name} films`,
    icon: "film", default_genre: "Short Film", stage_count: stages, required_inputs: [] };
}
const WORKFLOWS = [
  wf("creative_storytelling", "Creative Storytelling"), wf("ai_filmmaking", "AI Filmmaking"),
  wf("industrial_safety_lfi", "Industrial Safety LFI", 15),
];
const practice: Project = {
  id: 3, title: "The Lighthouse at Dawn", genre: "Short Film", description: "", status: "active", created_at: "2026-12-09T00:00:00Z",
  workflow_id: "creative_storytelling", workflow_name: "Creative Storytelling", updated_at: null, archived_at: null,
  progress: 0, current_stage: "creative_brief",
};

function setup(extra: Partial<Parameters<typeof TutorialPanel>[0]> = {}) {
  const props = {
    activePage: "dashboard", workflows: WORKFLOWS, projects: [] as Project[],
    onClose: vi.fn(), onNavigate: vi.fn(), onOpenProject: vi.fn(), ...extra,
  };
  const user = userEvent.setup();
  render(<TutorialPanel {...props} />);
  return { user, props };
}

beforeEach(() => window.localStorage.clear());

describe("lesson registry", () => {
  it("covers every sidebar item in sidebar order, the 19-module learning path, settings and troubleshooting", () => {
    expect(LESSONS.filter((l) => l.group === "pane").map((l) => l.nav)).toEqual(NAV_ORDER);
    const path = LESSONS.filter((l) => l.group === "path");
    expect(path).toHaveLength(19);
    expect(path[0].nav).toBe("dashboard");
    expect(path[1].nav).toBe("workflows");
    expect(path.some((l) => l.title.includes("Theme & Colour Palette Studio"))).toBe(true);
    expect(LESSONS.some((l) => l.id === "sys-piper")).toBe(true);
    expect(path.map((l) => l.title)).toEqual(path.map((_, i) => expect.stringContaining(`Module ${i + 1} —`)));
    expect(LESSONS[0].id).toBe("welcome");
    expect(TUTORIAL.groups.map((g) => g.id)).toEqual(["start", "path", "pane", "system", "trouble", "design", "manual"]);
    for (const g of TUTORIAL.groups) expect(LESSONS.some((l) => l.group === g.id)).toBe(true);
    expect(LESSONS.map((l) => l.number)).toEqual(LESSONS.map((_, i) => i));
    for (const l of LESSONS) {
      expect(l.minutes).toBeGreaterThan(0);
      expect(l.steps.length).toBeGreaterThan(0);
      if (l.nav) expect(NAV_LABELS[l.nav]).toBeTruthy();
      for (const s of l.steps) {
        if (s.diagram) expect(TUTORIAL.diagrams[s.diagram], s.diagram).toBeTruthy();
        if (s.chart) expect(TUTORIAL.charts[s.chart], s.chart).toBeTruthy();
        for (const link of s.links ?? []) expect(NAV_LABELS[link.page], link.page).toBeTruthy();
        for (const id of s.see ?? []) expect(findLesson(id), id).toBeTruthy();
      }
    }
  });

  it("has the 23-topic Settings manual with purpose, steps, why it matters and troubleshooting", () => {
    const manual = LESSONS.filter((l) => l.group === "manual");
    expect(manual).toHaveLength(23);
    expect(manual.map((l) => l.title)).toEqual(manual.map((_, i) => expect.stringContaining(`Topic ${i + 1} —`)));
    for (const l of manual) {
      expect(l.purpose.length).toBeGreaterThan(10);
      expect(l.steps.map((s) => s.title)).toEqual(["What it is and why it matters", "Step by step", "Common errors and troubleshooting"]);
      expect(l.steps[0].body.some((b) => b.startsWith("Why it matters:"))).toBe(true);
      expect(l.steps[1].body.length).toBeGreaterThan(1);
      expect(l.steps[2].body.length).toBeGreaterThan(0);
    }
    expect(manual.find((l) => l.id === "man-voice-library")!.steps[1].body).toHaveLength(10);
  });

  it("has the sixteen lifecycle diagrams and charts of measured data with units and sources", () => {
    for (const key of ["lifecycle", "workflow_to_film", "director", "screenplay_storyboard", "consistency", "multimodel",
      "discovery", "regeneration", "image_approval", "comfyui", "gpu", "voice", "video", "editing", "final_film", "backup"]) {
      expect(TUTORIAL.diagrams[key], key).toBeTruthy();
      expect(LESSONS.some((l) => l.steps.some((s) => s.diagram === key)), `${key} used`).toBe(true);
    }
    for (const [key, c] of Object.entries(TUTORIAL.charts)) {
      expect(c.unit && c.conditions && c.source, key).toBeTruthy();
      for (const s of c.series) expect(s.values).toHaveLength(c.categories.length);
      expect(LESSONS.some((l) => l.steps.some((s) => s.chart === key)), `${key} used`).toBe(true);
    }
    expect(TUTORIAL.app_version).toBe("1.0.0");
  });

  it("explains all eight workflows and uses one fictional example project", () => {
    expect(Object.keys(TUTORIAL.workflow_guidance).sort()).toEqual([...WORKFLOW_IDS].sort());
    expect(TUTORIAL.example.project).toBe("The Lighthouse at Dawn");
    expect(TUTORIAL.example.workflow_id).toBe("creative_storytelling");
  });

  it("links every quick-reference question to an existing lesson step", () => {
    for (const f of TUTORIAL.faq) {
      const lesson = findLesson(f.lesson);
      expect(lesson, f.q).toBeTruthy();
      expect(f.step).toBeLessThan(lesson!.steps.length);
    }
  });

  it.each([
    ["How do I create a project?", "workflows"],
    ["Why is Image Studio unavailable?", "images"],
    ["How do I generate a video?", "video"],
    ["How do I clone my voice?", "voice"],
    ["How do I approve a storyboard?", "storyboard"],
    ["How do I render a film?", "editing"],
    ["Where are my generated files stored?", "settings"],
    ["How do I back up my projects?", "settings"],
  ])("search answers %s", (question, lesson) => {
    const hits = searchTutorial(question);
    expect(hits[0]).toMatchObject({ kind: "faq", title: question });
    expect(hits[0].lesson.id).toBe(lesson);
  });
});

describe("TutorialPanel", () => {
  it("offers start, browse, lifecycle and search with progress", () => {
    setup();
    expect(screen.getByRole("button", { name: /Start from the beginning/ })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Browse modules/ })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Full project lifecycle/ })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Search help/ })).toBeInTheDocument();
    expect(screen.getByTestId("tutorial-progress-text")).toHaveTextContent(`0 of ${LESSONS.length} lessons complete`);
    expect(screen.queryByRole("button", { name: /Continue:/ })).not.toBeInTheDocument();
  });

  it("walks a lesson with Next and Previous and saves the guided position", async () => {
    const { user } = setup();
    await user.click(screen.getByRole("button", { name: /Start from the beginning/ }));
    expect(screen.getByTestId("tutorial-step-title")).toHaveTextContent("Step 1 of 5: What you will build");
    await user.click(screen.getByRole("button", { name: /^Next/ }));
    expect(screen.getByTestId("tutorial-step-title")).toHaveTextContent("Step 2 of 5");
    expect(loadProgress()).toMatchObject({ lesson: "welcome", step: 1 });
    await user.click(screen.getByRole("button", { name: /Previous/ }));
    expect(screen.getByTestId("tutorial-step-title")).toHaveTextContent("Step 1 of 5");
    expect(loadProgress().step).toBe(0);
  });

  it("completes a lesson and continues to the next one", async () => {
    const { user } = setup();
    await user.click(screen.getByRole("button", { name: /Start from the beginning/ }));
    for (let i = 0; i < LESSONS[0].steps.length - 1; i++) await user.click(screen.getByRole("button", { name: /^Next/ }));
    await user.click(screen.getByRole("button", { name: /Complete and continue/ }));
    expect(screen.getByRole("heading", { level: 2, name: "The complete production lifecycle" })).toBeInTheDocument();
    expect(loadProgress()).toMatchObject({ completed: ["welcome"], lesson: "lifecycle", step: 0 });
    expect(screen.getByTestId("tutorial-progress-text")).toHaveTextContent(`1 of ${LESSONS.length}`);
  });

  it("resumes where guided learning stopped (progress survives a restart)", async () => {
    window.localStorage.setItem(PROGRESS_KEY, JSON.stringify({ completed: ["welcome", "dashboard"], lesson: "workflows", step: 2 }));
    const { user } = setup();
    expect(screen.getByTestId("tutorial-progress-text")).toHaveTextContent(`2 of ${LESSONS.length}`);
    await user.click(screen.getByRole("button", { name: /Continue: Workflow Library/ }));
    expect(screen.getByTestId("tutorial-step-title")).toHaveTextContent("Step 3 of 5: Why the choice matters");
  });

  it("browsing a lesson never changes the saved position", async () => {
    window.localStorage.setItem(PROGRESS_KEY, JSON.stringify({ completed: [], lesson: "workflows", step: 2 }));
    const { user } = setup();
    await user.click(screen.getByRole("button", { name: /Browse modules/ }));
    await user.click(screen.getByTestId("tutorial-lesson-audio"));
    expect(screen.getByText(/Browsing — progress unchanged/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /^Next/ }));
    expect(loadProgress()).toMatchObject({ lesson: "workflows", step: 2 });
  });

  it("marks lessons complete, restarts and resets with confirmation", async () => {
    const { user } = setup();
    await user.click(screen.getByRole("button", { name: /Browse modules/ }));
    await user.click(screen.getByTestId("tutorial-lesson-voice"));
    await user.click(screen.getByRole("checkbox", { name: /Lesson complete/ }));
    expect(loadProgress().completed).toEqual(["voice"]);
    await user.click(screen.getByRole("button", { name: /Home/ }));
    await user.click(screen.getByRole("button", { name: /Reset progress…/ }));
    expect(loadProgress().completed).toEqual(["voice"]);
    await user.click(screen.getByRole("button", { name: /^Reset progress$/ }));
    expect(window.localStorage.getItem(PROGRESS_KEY)).toBeNull();
    expect(screen.getByTestId("tutorial-progress-text")).toHaveTextContent(`0 of ${LESSONS.length}`);
    await user.click(screen.getByRole("button", { name: /Restart the tutorial/ }));
    expect(screen.getByTestId("tutorial-step-title")).toHaveTextContent("Step 1 of 5: What you will build");
  });

  it("searches lessons and opens the matching step", async () => {
    const { user } = setup();
    await user.click(screen.getByRole("button", { name: /Search help/ }));
    await user.type(screen.getByRole("textbox", { name: "Search the tutorial" }), "back up projects");
    const results = screen.getByTestId("tutorial-search-results");
    await user.click(within(results).getByRole("button", { name: /How do I back up my projects\?/ }));
    expect(screen.getByTestId("tutorial-step-title")).toHaveTextContent("Backups and clean-up");
  });

  it("opens the module only when asked, and says when you are already there", async () => {
    const { user, props } = setup({ activePage: "images" });
    await user.click(screen.getByRole("button", { name: /Browse modules/ }));
    await user.click(screen.getByTestId("tutorial-lesson-editing"));
    await user.click(screen.getByRole("button", { name: "Open Editing Studio" }));
    expect(props.onNavigate).toHaveBeenCalledWith("editing");
    await user.click(screen.getByRole("button", { name: /Modules/ }));
    await user.click(screen.getByTestId("tutorial-lesson-images"));
    expect(screen.getByText("You are on this module")).toBeInTheDocument();
  });

  it("shows the eight-workflow guidance with live workflow data", async () => {
    const { user } = setup();
    await user.click(screen.getByRole("button", { name: /Browse modules/ }));
    await user.click(screen.getByTestId("tutorial-lesson-m02-workflows"));
    await user.click(screen.getByRole("button", { name: /^Next/ }));
    const table = screen.getByTestId("tutorial-workflow-table");
    expect(within(table).getByText("Industrial Safety LFI")).toBeInTheDocument();
    expect(within(table).getByText(/15 stages/)).toBeInTheDocument();
  });

  it("shows the lifecycle in order and opens a module lesson from it", async () => {
    const { user } = setup();
    await user.click(screen.getByRole("button", { name: /Full project lifecycle/ }));
    const items = within(screen.getByTestId("tutorial-lifecycle")).getAllByRole("listitem").map((li) => li.querySelector("strong")?.textContent);
    expect(items).toEqual([
      "Workflow Library", "My Projects", "AI Director", "Screenplay Studio", "Storyboards", "Image Studio", "Video Studio",
      "Audio Studio", "Voice Studio", "Editing Studio", "Asset Library", "Production", "Final film export",
    ]);
    await user.click(within(screen.getByTestId("tutorial-lifecycle")).getByRole("button", { name: /Storyboards/ }));
    expect(screen.getByRole("heading", { level: 2, name: /Storyboards/ })).toBeInTheDocument();
  });

  it("never creates the practice project; it explains how to make it", () => {
    const { props } = setup();
    expect(screen.getByTestId("tutorial-practice")).toHaveTextContent(/never creates or changes projects/);
    expect(props.onOpenProject).not.toHaveBeenCalled();
  });

  it("offers to open the practice project the user created", async () => {
    const { user, props } = setup({ projects: [practice] });
    await user.click(screen.getByRole("button", { name: /Open "The Lighthouse at Dawn"/ }));
    expect(props.onOpenProject).toHaveBeenCalledWith(practice);
  });

  it("highlights the real control with what, why and next, and exits with Escape", async () => {
    const target = document.createElement("button");
    target.setAttribute("data-tutorial", "nav-dashboard");
    target.textContent = "Dashboard";
    target.getBoundingClientRect = () => ({ top: 80, left: 20, width: 200, height: 36, right: 220, bottom: 116, x: 20, y: 80, toJSON: () => ({}) });
    document.body.appendChild(target);
    const { user, props } = setup();
    await user.click(screen.getByRole("button", { name: /Browse modules/ }));
    await user.click(screen.getByTestId("tutorial-lesson-dashboard"));
    await user.click(screen.getByRole("button", { name: /Show me/ }));
    const callout = await screen.findByRole("dialog", { name: "Tutorial highlight" });
    expect(within(callout).getByText("What")).toBeInTheDocument();
    expect(within(callout).getByText("Why")).toBeInTheDocument();
    expect(within(callout).getByText(/Production overview/)).toBeInTheDocument();
    await act(async () => { await new Promise((r) => setTimeout(r, 50)); });
    expect(screen.queryByText(/not on the screen right now/)).not.toBeInTheDocument();
    expect(document.querySelector(".cf-tut-spot-ring")).toHaveStyle({ top: "74px", left: "14px", width: "212px" });
    await user.keyboard("{Escape}");
    expect(screen.queryByTestId("tutorial-spotlight")).not.toBeInTheDocument();
    expect(props.onClose).not.toHaveBeenCalled();
    await user.keyboard("{Escape}");
    expect(props.onClose).toHaveBeenCalled();
    target.remove();
  });

  it("explains when the highlighted control is in another module", async () => {
    const { user, props } = setup();
    await user.click(screen.getByRole("button", { name: /Browse modules/ }));
    await user.click(screen.getByTestId("tutorial-lesson-editing"));
    for (let i = 0; i < 3; i++) await user.click(screen.getByRole("button", { name: /^Next/ }));
    await user.click(screen.getByRole("button", { name: /Show me/ }));
    expect(await screen.findByText(/not on the screen right now/)).toBeInTheDocument();
    await user.click(within(screen.getByRole("dialog", { name: "Tutorial highlight" })).getByRole("button", { name: "Open Editing Studio" }));
    expect(props.onNavigate).toHaveBeenCalledWith("editing");
  });

  it("groups the modules and shows the recommended learning path with the version", async () => {
    const { user } = setup();
    expect(screen.getByTestId("tutorial-version")).toHaveTextContent("Cinesaturn 1.0.0");
    expect(within(screen.getByTestId("tutorial-path")).getAllByRole("button")).toHaveLength(7);
    await user.click(screen.getByRole("button", { name: /Browse modules/ }));
    for (const g of TUTORIAL.groups) expect(screen.getByTestId(`tutorial-group-${g.id}`)).toBeInTheDocument();
    expect(within(screen.getByTestId("tutorial-group-path")).getAllByRole("listitem")).toHaveLength(19);
  });

  it("draws a lesson's Mermaid diagram offline with its caption, and can enlarge it", async () => {
    const { user } = setup();
    await user.click(screen.getByRole("button", { name: /Browse modules/ }));
    await user.click(screen.getByTestId("tutorial-lesson-m09-images"));
    const fig = await screen.findByTestId("tutorial-diagram-multimodel");
    expect(await within(fig).findByTestId("mermaid-svg")).toBeInTheDocument();
    expect(fig).toHaveTextContent(/Each shot uses its own saved model/);
    await user.click(within(fig).getByRole("button", { name: /Enlarge diagram/ }));
    expect(screen.getByRole("dialog", { name: "Multi-model image generation" })).toBeInTheDocument();
  });

  it("enlarges a diagram to a full-window overlay outside the side panel; Close, Escape and the backdrop return to the lesson", async () => {
    const { user, props } = setup();
    await user.click(screen.getByRole("button", { name: /Browse modules/ }));
    await user.click(screen.getByTestId("tutorial-lesson-man-image-models"));
    const fig = await screen.findByTestId("tutorial-diagram-discovery");
    await within(fig).findByTestId("mermaid-svg");
    const panel = screen.getByTestId("tutorial-panel");
    const enlarge = within(fig).getByRole("button", { name: "Enlarge diagram: Automatic model discovery and validation" });

    await user.click(enlarge);
    let zoom = screen.getByTestId("tutorial-diagram-zoom");
    expect(zoom.parentElement).toBe(document.body);            // portalled: not constrained by the side panel
    expect(panel.contains(zoom)).toBe(false);
    expect(zoom).toHaveAttribute("aria-modal", "true");
    expect(within(zoom).getByTestId("mermaid-svg")).toBeInTheDocument();
    const close = within(zoom).getByRole("button", { name: "Close enlarged diagram" });
    expect(close).toHaveFocus();
    // zoom controls: opens fitted; + and − change the level; 100% and Fit restore it
    const level = within(zoom).getByTestId("zoom-level");
    const fitted = level.textContent;
    await user.click(within(zoom).getByRole("button", { name: "Zoom in" }));
    expect(level.textContent).not.toBe(fitted);
    expect(parseInt(level.textContent!)).toBeGreaterThan(parseInt(fitted!));
    await user.click(within(zoom).getByRole("button", { name: "Zoom out" }));
    await user.click(within(zoom).getByRole("button", { name: "Zoom out" }));
    expect(parseInt(level.textContent!)).toBeLessThan(parseInt(fitted!));
    await user.click(within(zoom).getByRole("button", { name: "Reset zoom to 100%" }));
    expect(level).toHaveTextContent("100%");
    await user.click(within(zoom).getByRole("button", { name: "Fit to screen" }));
    expect(level.textContent).toBe(fitted);
    fireEvent.wheel(within(zoom).getByTestId("zoom-viewport"), { deltaY: -100, clientX: 10, clientY: 10 });
    expect(parseInt(level.textContent!)).toBeGreaterThan(parseInt(fitted!));
    const svgEl = within(zoom).getByTestId("mermaid-svg");
    expect(Number(svgEl.getAttribute("width"))).toBeGreaterThan(0);     // vector resized, not a bitmap
    await user.click(within(zoom).getByTestId("mermaid-svg")); // clicking the diagram keeps it open
    expect(screen.getByTestId("tutorial-diagram-zoom")).toBeInTheDocument();
    await user.click(close);
    expect(screen.queryByTestId("tutorial-diagram-zoom")).not.toBeInTheDocument();
    expect(enlarge).toHaveFocus();

    await user.click(enlarge);
    await user.keyboard("{Escape}");                            // closes only the diagram, not the tutorial
    expect(screen.queryByTestId("tutorial-diagram-zoom")).not.toBeInTheDocument();
    expect(props.onClose).not.toHaveBeenCalled();

    await user.click(enlarge);
    zoom = screen.getByTestId("tutorial-diagram-zoom");
    fireEvent.mouseDown(zoom);                                  // backdrop
    expect(screen.queryByTestId("tutorial-diagram-zoom")).not.toBeInTheDocument();
    expect(screen.getByTestId("tutorial-panel")).toBe(panel);   // same panel, same lesson
    expect(screen.getByTestId("tutorial-diagram-discovery")).toBe(fig);
  });

  it("shows measured charts with unit, conditions, source and the values", async () => {
    const { user } = setup();
    await user.click(screen.getByRole("button", { name: /Browse modules/ }));
    await user.click(screen.getByTestId("tutorial-lesson-m09-images"));
    await user.click(screen.getByRole("button", { name: /Step 3: Generate/ }));
    const chart = screen.getByTestId("tutorial-chart-model_time");
    expect(chart).toHaveTextContent(/seconds per image/);
    expect(chart).toHaveTextContent(/compare_20261211_143202/);
    expect(within(chart).getByRole("table")).toHaveTextContent("71.4");
  });

  it("contextual links open the real module and related lessons", async () => {
    const { user, props } = setup({ activePage: "dashboard" });
    await user.click(screen.getByRole("button", { name: /Browse modules/ }));
    await user.click(screen.getByTestId("tutorial-lesson-sys-models"));
    await user.click(screen.getByRole("button", { name: /Open Settings/ }));
    expect(props.onNavigate).toHaveBeenCalledWith("settings");
    await user.click(screen.getByRole("button", { name: /Modules/ }));
    await user.click(screen.getByTestId("tutorial-lesson-m09-images"));
    await user.click(screen.getByRole("button", { name: /Step 6: Compare/ }));
    await user.click(screen.getByRole("button", { name: /Read: Image Studio/ }));
    expect(screen.getByRole("heading", { level: 2, name: /Image Studio — frames, models and approval/ })).toBeInTheDocument();
  });

  it("widens for diagrams and never touches project data", async () => {
    const fetchSpy = vi.spyOn(window, "fetch");
    const { user } = setup();
    await user.click(screen.getByRole("button", { name: "Widen tutorial" }));
    expect(screen.getByTestId("tutorial-panel")).toHaveClass("wide");
    await user.click(screen.getByRole("button", { name: /Start from the beginning/ }));
    await user.click(screen.getByRole("button", { name: /^Next/ }));
    expect(fetchSpy).not.toHaveBeenCalled();
    fetchSpy.mockRestore();
  });
});
