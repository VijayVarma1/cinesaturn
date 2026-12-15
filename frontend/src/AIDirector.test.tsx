import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import AIDirector from "./AIDirector";
import { api } from "./api/client";
import type { ConceptContent, ConceptItem, ConceptVersion, DirectorState, Project } from "./types";

vi.mock("./api/client", () => ({
  api: {
    directorState: vi.fn(), selectConcept: vi.fn(), editConcept: vi.fn(), refineConcept: vi.fn(),
    regenerateConcept: vi.fn(), decideConceptRevision: vi.fn(), restoreConceptVersion: vi.fn(),
    duplicateConcept: vi.fn(), generateConcepts: vi.fn(), generatePlan: vi.fn(), approvePlan: vi.fn(),
  },
  API_URL: "",
}));
const mocked = vi.mocked(api);

const project: Project = {
  id: 5, title: "The Lighthouse at Dawn", genre: "Short Film", description: "", status: "active", created_at: "2026-12-09T00:00:00Z",
  workflow_id: "creative_storytelling", workflow_name: "Creative Storytelling", updated_at: null, archived_at: null,
  progress: 10, current_stage: "story_development",
};

function content(title: string): ConceptContent {
  return { title, logline: `${title} logline`, synopsis: `${title} narrative`, tone: "Proud", visual_style: "Dawn light",
    structure: ["Beat"], key_scenes: ["Scene"], characters: [], brief_alignment: [], risks: [] };
}

function v(id: number, cid: string, n: number, over: Partial<ConceptVersion> = {}): ConceptVersion {
  return { id, concept_id: cid, version: n, source: n === 1 ? "ai_generated" : "user_edited", status: "saved", summary: "",
    instruction: "", based_on_version_id: null, model_id: "qwen3-14b", created_at: "2026-12-09T10:00:00Z",
    saved_at: "2026-12-09T10:00:00Z", decided_at: null, approved_at: null, approved: false, current: true,
    content: content(`${cid} title v${n}`), ...over };
}

function item(current: ConceptVersion, extra: ConceptVersion[] = [], over: Partial<ConceptItem> = {}): ConceptItem {
  return { concept_id: current.concept_id, current, proposal: null, approved_version_id: null, versions: [current, ...extra], ...over };
}

function directorState(over: Partial<DirectorState> = {}): DirectorState {
  const c1v1 = v(1, "C1", 1, { current: false });
  return {
    project_id: 5, workflow_id: "creative_storytelling", workflow_name: "Creative Storytelling", enabled: true,
    disabled_reason: null, concept_stage: "story_development", concept_stage_status: "in_progress", locked: false,
    brief: { approved: true, version: 1, data: { story_idea: "A lighthouse painter returns to the coast at dawn" } }, last_job: null,
    concepts: { id: 40, kind: "concepts", version: 1, status: "draft", brief_version: 1, stale: false, based_on_output_id: null,
      selected_concept_id: null, job_id: null, model_id: "qwen3-14b", direction: "", created_at: "2026-12-09T10:00:00Z",
      approved_at: null, content: { concepts: [] } },
    concept_versions: [item(v(4, "C1", 2), [c1v1]), item(v(2, "C2", 1)), item(v(3, "C3", 1))],
    active_concept_job: null, selected: null, plan: null, approved_plan_id: null, history: [], ...over,
  };
}

function renderDirector() {
  return render(<AIDirector projects={[project]} projectsLoading={false} projectsError="" onOpenProject={() => {}} onCreateProject={() => {}} />);
}

beforeEach(() => {
  mocked.directorState.mockResolvedValue(directorState());
  mocked.editConcept.mockResolvedValue(directorState());
  mocked.selectConcept.mockResolvedValue(directorState());
  mocked.refineConcept.mockResolvedValue({} as never);
  mocked.regenerateConcept.mockResolvedValue({} as never);
});

describe("AI Director concept editing", () => {
  it("shows the current version of each concept with its actions", async () => {
    renderDirector();
    const c1 = await screen.findByTestId("concept-C1");
    expect(c1).toHaveTextContent("C1 · v2 · User-edited");
    expect(within(c1).getByRole("heading", { name: "C1 title v2" })).toBeInTheDocument();
    expect(screen.getByTestId("concept-C2")).toHaveTextContent("C2 · v1 · AI-generated");
  });

  it("saves an edit from the version the editor was opened on", async () => {
    const user = userEvent.setup();
    renderDirector();
    const c1 = await screen.findByTestId("concept-C1");
    await user.click(within(c1).getByRole("button", { name: "Edit" }));
    const dialog = screen.getByRole("dialog", { name: "Edit C1" });
    const title = within(dialog).getByRole("textbox", { name: "Concept title" });
    await user.clear(title);
    await user.type(title, "Dawn of the Refinery");
    await user.click(within(dialog).getByRole("button", { name: /Save as new version/ }));
    await waitFor(() => expect(mocked.editConcept).toHaveBeenCalled());
    const [pid, outputId, cid, saved, , base] = mocked.editConcept.mock.calls[0];
    expect([pid, outputId, cid, base]).toEqual([5, 40, "C1", 4]);
    expect(saved.title).toBe("Dawn of the Refinery");
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "Edit C1" })).not.toBeInTheDocument());
  });

  it("keeps the editor open with the server's reason when saving fails", async () => {
    const user = userEvent.setup();
    mocked.editConcept.mockRejectedValueOnce(new Error("C1 changed since you opened it (now version 3)."));
    renderDirector();
    await user.click(within(await screen.findByTestId("concept-C1")).getByRole("button", { name: "Edit" }));
    const dialog = screen.getByRole("dialog", { name: "Edit C1" });
    await user.type(within(dialog).getByRole("textbox", { name: "Concept title" }), "!");
    await user.click(within(dialog).getByRole("button", { name: /Save as new version/ }));
    expect(await within(dialog).findByRole("alert")).toHaveTextContent("changed since you opened it");
  });

  it("asks the AI to refine and regenerate single concepts", async () => {
    const user = userEvent.setup();
    renderDirector();
    const c1 = await screen.findByTestId("concept-C1");
    await user.click(within(c1).getByRole("button", { name: "Improve with AI" }));
    const dialog = screen.getByRole("dialog", { name: "Improve C1 with AI" });
    await user.type(within(dialog).getByRole("textbox", { name: "Instruction for the AI" }), "Make the ending more impactful");
    await user.click(within(dialog).getByRole("button", { name: /Ask the AI/ }));
    await waitFor(() => expect(mocked.refineConcept).toHaveBeenCalledWith(5, 40, "C1", "Make the ending more impactful"));

    const c2 = screen.getByTestId("concept-C2");
    await user.click(within(c2).getByRole("button", { name: "Regenerate" }));
    await user.click(within(c2).getByRole("button", { name: "Regenerate C2" }));
    await waitFor(() => expect(mocked.regenerateConcept).toHaveBeenCalledWith(5, 40, "C2", ""));
  });

  it("approves the exact current version", async () => {
    const user = userEvent.setup();
    renderDirector();
    const c1 = await screen.findByTestId("concept-C1");
    await user.click(within(c1).getByRole("button", { name: /Select this concept \(approve v2\)/ }));
    await waitFor(() => expect(mocked.selectConcept).toHaveBeenCalledWith(5, 40, "C1", 4));
  });

  it("shows which concept version is being revised", async () => {
    mocked.directorState.mockResolvedValue(directorState({
      last_job: { id: "j", project_id: 5, task: "creative_concept", provider_id: "ollama", model_id: "qwen3-14b", status: "running",
        result_text: null, result_json: null, error_code: null, error_message: null, prompt_tokens: null, completion_tokens: null,
        duration_ms: null, load_ms: null, generation_ms: null, tokens_per_second: null, created_at: new Date().toISOString(),
        started_at: null, finished_at: null } as never,
      active_concept_job: { job_id: "j", kind: "concept_refine", concept_id: "C1", status: "running" },
    }));
    renderDirector();
    expect(await screen.findByText(/Revising C1 with AI with/)).toBeInTheDocument();
    expect(within(screen.getByTestId("concept-C1")).getByText("The AI is revising this concept…")).toBeInTheDocument();
  });

  it("does not treat a plan for an older concept version as current", async () => {
    const approvedV2 = v(4, "C1", 2, { approved: true, approved_at: "2026-12-09T11:00:00Z" });
    mocked.directorState.mockResolvedValue(directorState({
      concept_versions: [item(approvedV2, [v(1, "C1", 1, { current: false })], { approved_version_id: 4 })],
      selected: { output_id: 40, concept: { id: "C1", ...approvedV2.content, version: 2, version_id: 4 } },
      plan: { id: 41, kind: "production_plan", version: 1, status: "draft", brief_version: 1, stale: false, based_on_output_id: 40,
        selected_concept_id: null, job_id: null, model_id: "qwen3-14b", direction: "", created_at: "2026-12-09T10:00:00Z",
        approved_at: null, content: { title: "Plan", summary: "", total_duration_seconds: 60, scenes: [], characters: [],
          locations: [], stage_plan: [], audio: { narration_style: "", music_direction: "" }, risks: [],
          concept: { id: "C1", title: "C1 title v1", logline: "", version: 1, version_id: 1 },
          validation: { warnings: [], scene_total_seconds: 60, target_seconds: 60 } } },
    }));
    renderDirector();
    expect(await screen.findByText("Not for the approved concept version")).toBeInTheDocument();
    expect(screen.getByText(/approved version/)).toHaveTextContent("C1 · approved version 2");
    expect(screen.queryByRole("button", { name: /Approve plan/ })).not.toBeInTheDocument();
  });
});
