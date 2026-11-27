import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { api } from "../api/client";
import { stage, stages } from "../test/fixtures";
import StagePipeline from "./StagePipeline";

vi.mock("../api/client", () => ({ api: { getProjectStages: vi.fn(), updateStage: vi.fn() }, API_URL: "" }));
const mocked = vi.mocked(api);

describe("StagePipeline approval gates", () => {
  beforeEach(() => {
    mocked.updateStage.mockResolvedValue(stage("x", 1, "approved"));
  });

  it("offers Approve only for a stage that is in review, and marks gated stages", async () => {
    mocked.getProjectStages.mockResolvedValue(stages([stage("concept", 1, "in_review"), stage("script", 2, "not_started")]));
    render(<StagePipeline projectId={1} />);
    expect(await screen.findByRole("button", { name: "Approve" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Request changes" })).toBeInTheDocument();
    expect(screen.getAllByTitle("Requires human approval")).toHaveLength(2);
    // the later stage cannot start while an earlier one is not approved
    expect(screen.queryByRole("button", { name: "Start" })).not.toBeInTheDocument();
  });

  it("never approves on its own: a stage in progress can only be submitted for review", async () => {
    mocked.getProjectStages.mockResolvedValue(stages([stage("concept", 1, "in_progress")]));
    render(<StagePipeline projectId={1} />);
    expect(await screen.findByRole("button", { name: "Submit for review" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Approve" })).not.toBeInTheDocument();
    expect(mocked.updateStage).not.toHaveBeenCalled();
  });

  it("sends the human's approval to the backend only when the button is pressed", async () => {
    mocked.getProjectStages.mockResolvedValue(stages([stage("concept", 1, "in_review")]));
    const onChange = vi.fn();
    render(<StagePipeline projectId={3} onChange={onChange} />);
    await userEvent.click(await screen.findByRole("button", { name: "Approve" }));
    await waitFor(() => expect(mocked.updateStage).toHaveBeenCalledWith(3, "concept", "approved"));
    expect(onChange).toHaveBeenCalled();
  });

  it("asks before reopening an approved stage and does nothing if cancelled", async () => {
    mocked.getProjectStages.mockResolvedValue(stages([stage("concept", 1, "approved")]));
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
    render(<StagePipeline projectId={1} />);
    await userEvent.click(await screen.findByRole("button", { name: /Reopen/ }));
    expect(confirm).toHaveBeenCalled();
    expect(mocked.updateStage).not.toHaveBeenCalled();
  });

  it("shows no actions in read-only mode", async () => {
    mocked.getProjectStages.mockResolvedValue(stages([stage("concept", 1, "in_review")]));
    render(<StagePipeline projectId={1} readOnly />);
    expect(await screen.findByText("In review")).toBeInTheDocument();
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it("starts the next stage once the earlier one is approved", async () => {
    mocked.getProjectStages.mockResolvedValue(stages([stage("concept", 1, "approved"), stage("script", 2, "not_started")]));
    render(<StagePipeline projectId={1} />);
    expect(await screen.findByRole("button", { name: "Start" })).toBeInTheDocument();
  });
});

describe("StagePipeline conditions", () => {
  it("shows an unmet reason only once when several conditions report it", async () => {
    const cond = (name: string, reason: string) => ({ name, description: name, satisfied: false, reason });
    mocked.getProjectStages.mockResolvedValue(stages([stage("story", 1, "not_started", {
      exit_conditions: [cond("concept_selected", "the creative brief is not approved"),
                        cond("production_plan_approved", "the creative brief is not approved")],
    })]));
    render(<StagePipeline projectId={1} />);
    expect(await screen.findAllByText("the creative brief is not approved")).toHaveLength(1);
  });
});
