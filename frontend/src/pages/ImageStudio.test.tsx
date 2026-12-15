import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { api } from "../api/client";
import { asset, imageState, project } from "../test/fixtures";
import type { ImageAsset, ImageReview } from "../types";
import ImageStudio from "./ImageStudio";

vi.mock("../api/client", () => ({
  api: { comfyuiStatus: vi.fn(async () => ({ state: "online", managed: true, detail: "ComfyUI is online", error: null, url: "http://127.0.0.1:8188", port: 8188, auto_start: true, startup_timeout_seconds: 240, comfyui_dir: "X", python: "P", python_source: "configured", log: "L" })), imageState: vi.fn(), reviewAsset: vi.fn(), regenerateAsset: vi.fn(), imageModels: vi.fn(async () => MODELS), setShotImageSettings: vi.fn(async () => ({ shot_id: "S1-01", model_key: null, quality_profile: null })), imageProfiles: vi.fn(async () => [{ key: "gpu_production", label: "GPU Production (default)", description: "30 steps", default: true }, { key: "high_quality", label: "High Quality (slower)", description: "refine", default: false }]), generateImages: vi.fn(), renderTextCards: vi.fn(), checkConsistency: vi.fn() },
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
    await waitFor(() => expect(mocked.regenerateAsset).toHaveBeenCalledWith(11, "identity", "Mara", null, null));
  });

  it("labels approvals made before validation as kept, not rewritten", async () => {
    mocked.imageState.mockResolvedValue(imageState([{ ...reviewed(11, { state: "approved", approved_before_validation: true, can_approve: false }), status: "approved" }]));
    open();
    expect(await screen.findByText(/Approved before these checks existed/)).toBeInTheDocument();
  });
});

describe("Image Studio models per shot", () => {
  it("shows each shot's model and saves a change for that shot only", async () => {
    mocked.imageState.mockResolvedValue(imageState([]));
    open();
    const select = await screen.findByLabelText("Image model for S1-01");
    expect(select).toHaveValue("");
    expect(screen.getByRole("option", { name: "RealVisXL V5.0" })).toBeInTheDocument();
    expect(screen.queryByRole("option", { name: /Untested XL/ })).not.toBeInTheDocument();   // not Ready
    await userEvent.selectOptions(select, "RealVisXL_V5.0_fp16.safetensors");
    await waitFor(() => expect(mocked.setShotImageSettings).toHaveBeenCalledWith(7, "S1-01", { model: "RealVisXL_V5.0_fp16.safetensors" }));
    await userEvent.selectOptions(screen.getByLabelText("Quality profile for S1-01"), "high_quality");
    await waitFor(() => expect(mocked.setShotImageSettings).toHaveBeenLastCalledWith(7, "S1-01", { profile: "high_quality" }));
  });

  it("loads the shot's saved model and shows the image's own model", async () => {
    const st = imageState([{ ...asset(11, "candidate"), model_key: "juggernautXL_ragnarok.safetensors", model_name: "Juggernaut XL" }]);
    st.shots[0].generation_settings = { model_key: "RealVisXL_V5.0_fp16.safetensors", quality_profile: null, effective_model: "RealVisXL_V5.0_fp16.safetensors", effective_profile: "gpu_production" };
    mocked.imageState.mockResolvedValue(st);
    open();
    expect(await screen.findByLabelText("Image model for S1-01")).toHaveValue("RealVisXL_V5.0_fp16.safetensors");
    expect(screen.getByText(/v1 · Juggernaut XL · seed 42/)).toBeInTheDocument();
  });

  it("regenerates with a different model", async () => {
    mocked.imageState.mockResolvedValue(imageState([{ ...reviewed(11, {}), model_key: "juggernautXL_ragnarok.safetensors", model_name: "Juggernaut XL" }]));
    mocked.regenerateAsset.mockResolvedValue({ queued: 1, job_ids: ["j"] });
    open();
    await userEvent.click(await screen.findByRole("button", { name: /^Regenerate$/ }));
    const dialog = screen.getByRole("dialog", { name: "Regenerate image" });
    expect(dialog).toHaveTextContent("Previous: v1 · Juggernaut XL");
    await userEvent.selectOptions(screen.getByLabelText("Regeneration model"), "RealVisXL_V5.0_fp16.safetensors");
    expect(dialog).toHaveTextContent("not transferred");
    await userEvent.click(screen.getAllByRole("button", { name: /Regenerate/ })[0]);
    await waitFor(() => expect(mocked.regenerateAsset).toHaveBeenCalledWith(11, "anatomy", null, "RealVisXL_V5.0_fp16.safetensors", null));
  });
});

const MODEL_BASE = { path: "D:/m", family: "SDXL", architecture: "sdxl", version: "x", file_bytes: 7e9, sha256: null, licence: "l", source: "s",
  detail: "", dependencies: [], reference_conditioning: "SDXL IPAdapter", settings: {}, settings_source: "", recommended_resolution: "1344x768",
  vram: "11.8 GB", validation: null };
const MODELS = { default: "juggernautXL_ragnarok.safetensors", models: [
  { ...MODEL_BASE, key: "juggernautXL_ragnarok.safetensors", file_name: "juggernautXL_ragnarok.safetensors", display_name: "Juggernaut XL", status: "ready" as const, status_label: "Ready", selectable: true, default: true },
  { ...MODEL_BASE, key: "RealVisXL_V5.0_fp16.safetensors", file_name: "RealVisXL_V5.0_fp16.safetensors", display_name: "RealVisXL V5.0", status: "ready" as const, status_label: "Ready", selectable: true, default: false },
  { ...MODEL_BASE, key: "untested.safetensors", file_name: "untested.safetensors", display_name: "Untested XL", status: "available" as const, status_label: "Available - not validated yet", selectable: false, default: false },
] };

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
