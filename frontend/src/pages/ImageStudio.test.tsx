import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { api } from "../api/client";
import { asset, imageState, project } from "../test/fixtures";
import ImageStudio from "./ImageStudio";

vi.mock("../api/client", () => ({
  api: { comfyuiStatus: vi.fn(async () => ({ state: "online", managed: true, detail: "ComfyUI is online", error: null, url: "http://127.0.0.1:8188", port: 8188, auto_start: true, startup_timeout_seconds: 240, comfyui_dir: "X", python: "P", python_source: "configured", log: "L" })), imageState: vi.fn(), reviewAsset: vi.fn(), generateImages: vi.fn(), renderTextCards: vi.fn(), checkConsistency: vi.fn() },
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
});
