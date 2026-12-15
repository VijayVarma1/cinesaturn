import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import type { ConceptContent, ConceptItem, ConceptVersion } from "../types";
import { ConceptCard, ConceptEditor, ProposalReview, RefinePanel, VersionHistory } from "./ConceptPanels";
import { fromForm, toForm, wordDiff } from "./conceptUtils";

function content(title: string, over: Partial<ConceptContent> = {}): ConceptContent {
  return {
    title, logline: `${title} logline.`, synopsis: `The refinery wakes at dawn. ${title}.`, tone: "Proud",
    visual_style: "Golden hour", structure: ["Night shift", "Sunrise"], key_scenes: ["Control room", "Flare stack"],
    characters: [{ name: "Asha", description: "Shift engineer" }],
    brief_alignment: [{ brief_field: "Story idea", how_addressed: "Dawn at the refinery" }], risks: ["Night shots"], ...over,
  };
}

function version(id: number, n: number, over: Partial<ConceptVersion> = {}): ConceptVersion {
  return {
    id, concept_id: "C1", version: n, source: n === 1 ? "ai_generated" : "user_edited", status: "saved",
    summary: n === 1 ? "Original AI generation" : "Edited: Title", instruction: "", based_on_version_id: n > 1 ? id - 1 : null,
    model_id: "qwen3-14b", created_at: "2026-12-09T10:00:00Z", saved_at: "2026-12-09T10:00:00Z", decided_at: null,
    approved_at: null, approved: false, current: false, content: content(`Title ${n}`), ...over,
  };
}

function item(over: Partial<ConceptItem> = {}): ConceptItem {
  const v1 = version(1, 1);
  const v2 = version(2, 2, { current: true });
  return { concept_id: "C1", current: v2, proposal: null, approved_version_id: null, versions: [v2, v1], ...over };
}

const noop = () => {};
function card(props: Partial<Parameters<typeof ConceptCard>[0]> = {}) {
  const handlers = {
    onView: vi.fn(), onEdit: vi.fn(), onRefine: vi.fn(), onRegenerate: vi.fn(), onDuplicate: vi.fn(), onHistory: vi.fn(),
    onReview: vi.fn(), onApprove: vi.fn(),
  };
  render(<ConceptCard item={item()} canEdit canApprove busy={false} working={null} {...handlers} {...props} />);
  return handlers;
}

describe("concept utilities", () => {
  it("diffs words and keeps unchanged text", () => {
    expect(wordDiff("the ending is quiet", "the ending is bold")).toEqual([
      { text: "the ending is ", kind: "same" }, { text: "quiet", kind: "removed" }, { text: "bold", kind: "added" },
    ]);
  });

  it("round-trips the editor form, one list item per line", () => {
    const c = content("Dawn");
    expect(fromForm(toForm(c))).toEqual(c);
    const form = toForm(c);
    form.characters = "Asha: Lead engineer\nRavi: Operator on night shift";
    form.key_scenes = " One \n\nTwo ";
    const back = fromForm(form);
    expect(back.characters).toEqual([{ name: "Asha", description: "Lead engineer" }, { name: "Ravi", description: "Operator on night shift" }]);
    expect(back.key_scenes).toEqual(["One", "Two"]);
  });
});

describe("ConceptCard", () => {
  it("shows the current version and every action", async () => {
    const user = userEvent.setup();
    const h = card();
    const c = screen.getByTestId("concept-C1");
    expect(c).toHaveTextContent("C1 · v2 · User-edited");
    expect(within(c).getByRole("heading", { name: "Title 2" })).toBeInTheDocument();
    for (const [name, fn] of [["View", h.onView], ["Edit", h.onEdit], ["Improve with AI", h.onRefine],
      ["Duplicate", h.onDuplicate], ["Versions (2)", h.onHistory]] as const) {
      await user.click(within(c).getByRole("button", { name }));
      expect(fn).toHaveBeenCalled();
    }
    await user.click(within(c).getByRole("button", { name: /Select this concept \(approve v2\)/ }));
    expect(h.onApprove).toHaveBeenCalled();
  });

  it("regenerates one concept with an optional direction", async () => {
    const user = userEvent.setup();
    const h = card();
    await user.click(screen.getByRole("button", { name: "Regenerate" }));
    expect(screen.getByText(/The other concepts stay as they are/)).toBeInTheDocument();
    await user.type(screen.getByRole("textbox", { name: /Direction for regenerating C1/ }), "night shift");
    await user.click(screen.getByRole("button", { name: "Regenerate C1" }));
    expect(h.onRegenerate).toHaveBeenCalledWith("night shift");
  });

  it("announces a pending AI proposal and blocks another refinement", async () => {
    const user = userEvent.setup();
    const h = card({ item: item({ proposal: version(3, 3, { status: "proposed", source: "ai_refined", summary: "Stronger ending." }) }) });
    expect(screen.getByText(/AI revision v3 is ready: Stronger ending\./)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Improve with AI" })).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "Review" }));
    expect(h.onReview).toHaveBeenCalled();
  });

  it("warns when the approved version is older than the current one", () => {
    const v1 = version(1, 1, { approved: true, approved_at: "2026-12-09T11:00:00Z" });
    const v2 = version(2, 2, { current: true });
    card({ item: item({ current: v2, versions: [v2, v1], approved_version_id: 1 }) });
    expect(screen.getByText(/Approved: v1\. The current v2 is newer and not approved/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /approve v2/ })).toBeInTheDocument();
  });

  it("marks an approved current version and hides approval", () => {
    const v2 = version(2, 2, { current: true, approved: true, approved_at: "2026-12-09T11:00:00Z" });
    card({ item: item({ current: v2, versions: [v2, version(1, 1)], approved_version_id: 2 }) });
    expect(screen.getByText("Approved v2")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Select this concept/ })).not.toBeInTheDocument();
  });

  it("disables editing actions when concepts are locked", () => {
    card({ canEdit: false, canApprove: false });
    for (const name of ["Edit", "Improve with AI", "Regenerate", "Duplicate"]) {
      expect(screen.getByRole("button", { name })).toBeDisabled();
    }
    expect(screen.getByRole("button", { name: "View" })).toBeEnabled();
  });
});

describe("ConceptEditor", () => {
  it("edits every field and saves a new version", async () => {
    const user = userEvent.setup();
    const onSave = vi.fn();
    render(<ConceptEditor version={version(2, 2, { current: true })} busy={false} error="" onSave={onSave} onClose={noop} />);
    const save = screen.getByRole("button", { name: /Save as new version/ });
    expect(save).toBeDisabled();
    await user.clear(screen.getByRole("textbox", { name: "Concept title" }));
    await user.type(screen.getByRole("textbox", { name: "Concept title" }), "The Lighthouse at Dawn");
    const narrative = screen.getByRole("textbox", { name: "Full narrative / story" });
    await user.clear(narrative);
    await user.type(narrative, "A long narrative.");
    await user.clear(screen.getByRole("textbox", { name: "Tone and emotional direction" }));
    await user.type(screen.getByRole("textbox", { name: "Tone and emotional direction" }), "Hopeful");
    await user.type(screen.getByRole("textbox", { name: "Revision note" }), "New title");
    expect(screen.getByText("Unsaved changes")).toBeInTheDocument();
    await user.click(save);
    const [saved, note] = onSave.mock.calls[0];
    expect(saved).toMatchObject({ title: "The Lighthouse at Dawn", synopsis: "A long narrative.", tone: "Hopeful", key_scenes: ["Control room", "Flare stack"] });
    expect(note).toBe("New title");
  });

  it("warns when the narrative no longer mentions a listed character", async () => {
    const user = userEvent.setup();
    render(<ConceptEditor version={version(2, 2)} busy={false} error="" onSave={noop} onClose={noop} />);
    expect(screen.queryByTestId("concept-consistency")).not.toBeInTheDocument();
    const narrative = screen.getByRole("textbox", { name: "Full narrative / story" });
    await user.clear(narrative);
    await user.type(narrative, "Ravi walks the pipe racks at dawn.");
    expect(screen.getByTestId("concept-consistency")).toHaveTextContent("names Asha, who is not in the narrative");
    const characters = screen.getByRole("textbox", { name: "Characters" });
    await user.clear(characters);
    await user.type(characters, "Ravi: Operator");
    expect(screen.queryByTestId("concept-consistency")).not.toBeInTheDocument();
  });

  it("asks before discarding unsaved changes", async () => {
    const user = userEvent.setup();
    const onClose = vi.fn();
    render(<ConceptEditor version={version(2, 2)} busy={false} error="" onSave={noop} onClose={onClose} />);
    await user.type(screen.getByRole("textbox", { name: "Concept title" }), "!");
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(onClose).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: "Keep editing" }));
    await user.keyboard("{Escape}");
    await user.click(screen.getByRole("button", { name: "Discard changes" }));
    expect(onClose).toHaveBeenCalled();
  });

  it("shows save errors in the editor", () => {
    render(<ConceptEditor version={version(2, 2)} busy={false} error="C1 changed since you opened it" onSave={noop} onClose={noop} />);
    expect(screen.getByRole("alert")).toHaveTextContent("changed since you opened it");
  });
});

describe("AI refinement", () => {
  it("sends an instruction, with suggestions", async () => {
    const user = userEvent.setup();
    const onSubmit = vi.fn();
    render(<RefinePanel version={version(2, 2)} busy={false} error="" onSubmit={onSubmit} onClose={noop} />);
    expect(screen.getByText(/arrives as a/)).toHaveTextContent("Your current version is not changed until you accept");
    await user.click(screen.getByRole("button", { name: "Make the ending more impactful." }));
    await user.click(screen.getByRole("button", { name: /Ask the AI for a revision/ }));
    expect(onSubmit).toHaveBeenCalledWith("Make the ending more impactful.");
  });

  it("reviews a proposal as a diff and accepts or rejects it", async () => {
    const user = userEvent.setup();
    const onDecide = vi.fn();
    const current = version(2, 2, { current: true, content: content("Dawn", { synopsis: "The ending is quiet." }) });
    const proposal = version(3, 3, { status: "proposed", source: "ai_refined", instruction: "Make the ending more impactful.",
      summary: "Stronger ending.", content: content("Dawn", { synopsis: "The ending is triumphant." }) });
    render(<ProposalReview current={current} proposal={proposal} busy={false} onDecide={onDecide} onClose={noop} />);
    const diff = screen.getByTestId("concept-diff");
    expect(diff).toHaveTextContent("1 field(s) changed");
    expect(diff.querySelector("del")).toHaveTextContent("quiet.");
    expect(diff.querySelector("ins")).toHaveTextContent("triumphant.");
    expect(screen.getByText(/You asked:/).parentElement).toHaveTextContent("Make the ending more impactful.");
    await user.click(screen.getByRole("button", { name: /Accept as v3/ }));
    await user.click(screen.getByRole("button", { name: "Reject revision" }));
    expect(onDecide.mock.calls).toEqual([[true], [false]]);
  });
});

describe("VersionHistory", () => {
  const v1 = version(1, 1);
  const v2 = version(2, 2, { approved: true, approved_at: "2026-12-09T11:00:00Z" });
  const v3 = version(3, 3, { source: "ai_refined", current: true, content: content("Title 3", { tone: "Triumphant" }) });
  const v4 = version(4, 4, { source: "ai_refined", status: "rejected" });
  const hist: ConceptItem = { concept_id: "C1", current: v3, proposal: null, approved_version_id: 2, versions: [v4, v3, v2, v1] };

  it("lists every version with source, status and actions, and compares two", async () => {
    const user = userEvent.setup();
    const h = { onView: vi.fn(), onRestore: vi.fn(), onApprove: vi.fn(), onDuplicate: vi.fn() };
    render(<VersionHistory item={hist} canEdit canApprove busy={false} onClose={noop} {...h} />);
    const rows = screen.getAllByRole("row").slice(1);
    expect(rows.map((r) => r.querySelector("strong")?.textContent)).toEqual(["v4", "v3", "v2", "v1"]);
    expect(rows[0]).toHaveTextContent("Rejected");
    expect(rows[1]).toHaveTextContent("Current");
    expect(rows[2]).toHaveTextContent("Approved");
    expect(rows[3]).toHaveTextContent("AI-generated");

    await user.click(screen.getByRole("button", { name: /Compare the original \(v1\) with the current version \(v3\)/ }));
    const diff = screen.getByTestId("concept-diff");
    expect(diff).toHaveTextContent("C1 v1 (AI-generated) → C1 v3 (AI-refined)");
    expect(within(diff).getByText("Tone")).toBeInTheDocument();

    await user.click(within(rows[3]).getByRole("button", { name: /Restore/ }));
    expect(h.onRestore).toHaveBeenCalledWith(v1);
    await user.click(within(rows[1]).getByRole("button", { name: /Approve v3/ }));
    expect(h.onApprove).toHaveBeenCalledWith(v3);
    expect(within(rows[0]).queryByRole("button", { name: /Approve/ })).not.toBeInTheDocument();
  });

  it("compares any two ticked versions", async () => {
    const user = userEvent.setup();
    render(<VersionHistory item={hist} canEdit canApprove busy={false} onClose={noop} onView={noop} onRestore={noop} onApprove={noop} onDuplicate={noop} />);
    await user.click(screen.getByRole("checkbox", { name: "Compare C1 v3" }));
    expect(screen.getByText("Tick one more version to compare.")).toBeInTheDocument();
    await user.click(screen.getByRole("checkbox", { name: "Compare C1 v2" }));
    expect(screen.getByTestId("concept-diff")).toHaveTextContent("C1 v2 (User-edited) → C1 v3 (AI-refined)");
  });
});
