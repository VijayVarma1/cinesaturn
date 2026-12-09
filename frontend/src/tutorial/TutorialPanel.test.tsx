import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { Project, WorkflowSummary } from "../types";
import { LESSONS, NAV_LABELS, TUTORIAL, findLesson, searchTutorial } from "./lessons";
import { PROGRESS_KEY, loadProgress } from "./progress";
import TutorialPanel from "./TutorialPanel";

const NAV_ORDER = [
  "dashboard", "workflows", "projects", "ai-director", "screenplay", "storyboard", "images", "video", "audio", "voice",
  "editing", "assets", "production", "settings",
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
  id: 3, title: "The Last Sunrise", genre: "Short Film", description: "", status: "active", created_at: "2026-12-09T00:00:00Z",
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
  it("covers all 14 navigation modules in navigation order, plus welcome and the lifecycle", () => {
    const navLessons = LESSONS.filter((l) => l.nav).map((l) => l.nav);
    expect(navLessons).toEqual(NAV_ORDER);
    expect(LESSONS[0].id).toBe("welcome");
    expect(LESSONS[LESSONS.length - 1].id).toBe("lifecycle");
    for (const l of LESSONS) {
      expect(l.minutes).toBeGreaterThan(0);
      expect(l.steps.length).toBeGreaterThan(0);
      if (l.nav) expect(NAV_LABELS[l.nav]).toBeTruthy();
    }
  });

  it("explains all eight workflows and uses one fictional example project", () => {
    expect(Object.keys(TUTORIAL.workflow_guidance).sort()).toEqual([...WORKFLOW_IDS].sort());
    expect(TUTORIAL.example.project).toBe("The Last Sunrise");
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
    expect(screen.getByTestId("tutorial-step-title")).toHaveTextContent("Step 1 of 4: What you will build");
    await user.click(screen.getByRole("button", { name: /^Next/ }));
    expect(screen.getByTestId("tutorial-step-title")).toHaveTextContent("Step 2 of 4");
    expect(loadProgress()).toMatchObject({ lesson: "welcome", step: 1 });
    await user.click(screen.getByRole("button", { name: /Previous/ }));
    expect(screen.getByTestId("tutorial-step-title")).toHaveTextContent("Step 1 of 4");
    expect(loadProgress().step).toBe(0);
  });

  it("completes a lesson and continues to the next one", async () => {
    const { user } = setup();
    await user.click(screen.getByRole("button", { name: /Start from the beginning/ }));
    for (let i = 0; i < LESSONS[0].steps.length - 1; i++) await user.click(screen.getByRole("button", { name: /^Next/ }));
    await user.click(screen.getByRole("button", { name: /Complete and continue/ }));
    expect(screen.getByRole("heading", { level: 2, name: "Dashboard" })).toBeInTheDocument();
    expect(loadProgress()).toMatchObject({ completed: ["welcome"], lesson: "dashboard", step: 0 });
    expect(screen.getByTestId("tutorial-progress-text")).toHaveTextContent(`1 of ${LESSONS.length}`);
  });

  it("resumes where guided learning stopped (progress survives a restart)", async () => {
    window.localStorage.setItem(PROGRESS_KEY, JSON.stringify({ completed: ["welcome", "dashboard"], lesson: "workflows", step: 2 }));
    const { user } = setup();
    expect(screen.getByTestId("tutorial-progress-text")).toHaveTextContent(`2 of ${LESSONS.length}`);
    await user.click(screen.getByRole("button", { name: /Continue: Workflow Library/ }));
    expect(screen.getByTestId("tutorial-step-title")).toHaveTextContent("Step 3 of 4: Why the choice matters");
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
    expect(screen.getByTestId("tutorial-step-title")).toHaveTextContent("Step 1 of 4: What you will build");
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
    await user.click(screen.getByTestId("tutorial-lesson-workflows"));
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
    await user.click(screen.getByRole("button", { name: /Open "The Last Sunrise"/ }));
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
});
