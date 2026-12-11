import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { api } from "../api/client";
import { asset, imageState, project } from "../test/fixtures";
import type { ImageAsset, ImageReview } from "../types";
import ImageStudio from "./ImageStudio";

vi.mock("../api/client", () => ({
  api: { comfyuiStatus: vi.fn(async () => ({ state: "online", managed: true, detail: "ComfyUI is online", error: null, url: "http://127.0.0.1:8188", port: 8188, auto_start: true, startup_timeout_seconds: 240, comfyui_dir: "X", python: "P", python_source: "configured", log: "L" })), imageState: vi.fn(), reviewAsset: vi.fn(), regenerateAsset: vi.fn(), imageProfiles: vi.fn(async () => [{ key: "gpu_production", label: "GPU Production (default)", description: "30 steps", default: true }, { key: "high_quality", label: "High Quality (slower)", description: "refine", default: false }]), generateImages: vi.fn(), renderTextCards: vi.fn(), checkConsistency: vi.fn() },
  API_URL: "",
}));
const mocked = vi.mocked(api);

function open() {
  return render(<ImageStudio projects={[project]} projectsLoading={false} projectsError="" onOpenProject={() => undefined} />);
}

describe("Image Studio review", () => {
  it("lets the reviewer approve or reject a candidate, one explicit click each", async () => {
    mocked.imageState.mockResolvedValue(imageState([asset(11, "candidate")]));
    mocked.reviewAsset.mockResolvedValue({} as never);
    open();
    await userEvent.click(await screen.findByRole("button", { name: /Approve/ }));
    await waitFor(() => expect(mocked.reviewAsset).toHaveBeenCalledWith(11, "approve"));
    expect(mocked.reviewAsset).toHaveBeenCalledTimes(1);
    await userEvent.click(screen.getByRole("button", { name: /Reject/ }));
    await waitFor(() => expect(mocked.reviewAsset).toHaveBeenLastCalledWith(11, "reject"));
  });

  it("does not offer Approve again for an approved image, nor Reject for a rejected one", async () => {
    mocked.imageState.mockResolvedValue(imageState([asset(11, "approved", 1), asset(12, "rejected", 2)]));
    open();
    expect(await screen.findAllByRole("button", { name: /Approve/ })).toHaveLength(1);   // only for the rejected one
    expect(screen.getAllByRole("button", { name: /Reject/ })).toHaveLength(1);           // only for the approved one
  });

  it("hides review actions once the stage is locked for approval", async () => {
    mocked.imageState.mockResolvedValue(imageState([asset(11, "candidate")], { locked: true }));
    open();
    expect(await screen.findByText("candidate")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Approve/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Reject/ })).not.toBeInTheDocument();
  });

  it("blocks generation while the GPU needs recovery", async () => {
    mocked.imageState.mockResolvedValue(imageState([], {
      gpu: { state: "recovery_required", detail: "Ollama did not release memory.", evidence: {}, updated_at: "" },
    }));
    open();
    expect(await screen.findByRole("button", { name: /Generate 1 missing/ })).toBeDisabled();
    expect(screen.getByText(/Ollama did not release memory/)).toBeInTheDocument();
  });

  it("blocks approval of an image whose technical check failed and says why", async () => {
    mocked.imageState.mockResolvedValue(imageState([reviewed(11, {
      state: "technical_failed", can_approve: false,
      technical: { status: "failed", reasons: ["The image is broken up into fine colour noise - a corrupted generation, not a picture."], metrics: { chroma_hf: 0.19, edgy_share: 0.44, std: 0.2 } },
      approval_blockers: ["Technical check failed: The image is broken up into fine colour noise - a corrupted generation, not a picture."],
    })]));
    open();
    expect(await screen.findByText("Technical check failed")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Approve/ })).toBeDisabled();
    expect(screen.getAllByText(/fine colour noise/).length).toBeGreaterThan(0);
  });

  it("asks the reviewer to look first when a reference check failed, then approves with acknowledgement", async () => {
    mocked.imageState.mockResolvedValue(imageState([reviewed(11, {
      state: "awaiting_review",
      reference: { status: "problems", advisory: true, problems: ["Mara: the check did not finish - not verified"] },
      needs_acknowledgement: ["Mara: the check did not finish - not verified"],
    })]));
    mocked.reviewAsset.mockResolvedValue({} as never);
    open();
    await userEvent.click(await screen.findByRole("button", { name: /^Approve$/ }));
    expect(mocked.reviewAsset).not.toHaveBeenCalled();
    expect(screen.getByRole("alertdialog", { name: "Confirm approval" })).toHaveTextContent("not verified");
    await userEvent.click(screen.getByRole("button", { name: /I looked at it/ }));
    await waitFor(() => expect(mocked.reviewAsset).toHaveBeenCalledWith(11, "approve", "", true));
  });

  it("regenerates with the reason the reviewer chose and shows details", async () => {
    const a = { ...reviewed(11, {}), reference_settings: [{ name: "Mara", adapter: "face", weight: 0.85 }],
      generation: { model: "juggernaut-xl", checkpoint: "juggernautXL_ragnarok.safetensors", duration_ms: 23600, settings: { steps: 30, cfg: 4.5, sampler: "dpmpp_2m", scheduler: "karras" } } } as ImageAsset;
    mocked.imageState.mockResolvedValue(imageState([a]));
    mocked.regenerateAsset.mockResolvedValue({ queued: 1, job_ids: ["j"] });
    open();
    await userEvent.click(await screen.findByRole("button", { name: /Details/ }));
    expect(screen.getByTestId("details-11")).toHaveTextContent("30 steps · CFG 4.5");
    expect(screen.getByTestId("details-11")).toHaveTextContent("Mara (face) 0.85");
    await userEvent.click(screen.getByRole("button", { name: /Regenerate/ }));
    await userEvent.selectOptions(screen.getByLabelText("Regeneration reason"), "identity");
    await userEvent.selectOptions(screen.getByLabelText("Which reference"), "Mara");
    await userEvent.click(screen.getAllByRole("button", { name: /Regenerate/ })[0]);
    await waitFor(() => expect(mocked.regenerateAsset).toHaveBeenCalledWith(11, "identity", "Mara"));
  });

  it("labels approvals made before validation as kept, not rewritten", async () => {
    mocked.imageState.mockResolvedValue(imageState([{ ...reviewed(11, { state: "approved", approved_before_validation: true, can_approve: false }), status: "approved" }]));
    open();
    expect(await screen.findByText(/Approved before these checks existed/)).toBeInTheDocument();
  });
});

describe("Image Studio quality profiles", () => {
  it("sends the chosen tested profile with the generation", async () => {
    mocked.imageState.mockResolvedValue(imageState([]));
    mocked.generateImages.mockResolvedValue({ queued: 1, job_ids: ["j"] });
    open();
    await userEvent.selectOptions(await screen.findByLabelText("Image quality profile"), "high_quality");
    await userEvent.click(screen.getByRole("button", { name: /Generate 1 missing/ }));
    await waitFor(() => expect(mocked.generateImages).toHaveBeenCalledWith(7, "missing", undefined, "high_quality"));
  });
});

function reviewed(id: number, review: Partial<ImageReview>): ImageAsset {
  return {
    ...asset(id, "candidate"),
    review: {
      state: "technically_validated", technical: { status: "passed", reasons: [], metrics: { chroma_hf: 0.05, edgy_share: 0.12, std: 0.24 } },
      reference: { status: "not_checked", advisory: true, problems: [] }, can_approve: true, approval_blockers: [],
      needs_acknowledgement: [], approved_before_validation: false, approval: null, ...review,
    },
  };
}
