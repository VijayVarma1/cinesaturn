import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { api } from "../api/client";
import ImageModelsPanel from "./ImageModelsPanel";

vi.mock("../api/client", () => ({
  api: { imageModels: vi.fn(), rescanImageModels: vi.fn(), validateImageModel: vi.fn(), setDefaultImageModel: vi.fn() },
  API_URL: "",
}));
const mocked = vi.mocked(api);

const base = { path: "D:/models/checkpoints/x", family: "SDXL", architecture: "sdxl", version: "Unknown", file_bytes: 6.9e9,
  sha256: null, licence: "Unknown", source: "Unknown", dependencies: [{ kind: "ipadapter", name: "ip-adapter-plus_sdxl_vit-h.safetensors", found: true }],
  reference_conditioning: "SDXL IPAdapter Plus", settings: { steps: 30, cfg: 5, sampler: "dpmpp_2m", scheduler: "karras" },
  settings_source: "generic SDXL settings - not calibrated for this model", recommended_resolution: "1344x768", vram: "~10 GB estimated", validation: null };
const list = { default: "jugg.safetensors", folders: ["D:/models/checkpoints"], models: [
  { ...base, key: "jugg.safetensors", file_name: "jugg.safetensors", display_name: "Juggernaut XL", status: "ready" as const, status_label: "Ready", detail: "Validated", selectable: true, default: true },
  { ...base, key: "new.safetensors", file_name: "new.safetensors", display_name: "New XL", status: "available" as const, status_label: "Available - not validated yet", detail: "Run Validate", selectable: false, default: false },
  { ...base, key: "sd15.safetensors", file_name: "sd15.safetensors", display_name: "sd15", status: "unsupported_architecture" as const, status_label: "Unsupported architecture", detail: "SD 1.x not supported", selectable: false, default: false },
  { ...base, key: "gone.safetensors", file_name: "gone.safetensors", display_name: "gone", status: "missing" as const, status_label: "File not found (moved or removed)", detail: "moved", selectable: false, default: false },
] };

describe("Settings → Image models", () => {
  it("lists every discovered model with its status, and only Ready models can become the default", async () => {
    mocked.imageModels.mockResolvedValue(list);
    render(<ImageModelsPanel />);
    expect(await screen.findByText("Juggernaut XL")).toBeInTheDocument();
    expect(screen.getByText("Unsupported architecture")).toBeInTheDocument();
    expect(screen.getByText("File not found (moved or removed)")).toBeInTheDocument();
    const newCard = screen.getByTestId("model-new.safetensors");
    expect(newCard.querySelector("button[title*='Only a validated']")).toBeDisabled();
    expect(screen.getByTestId("model-sd15.safetensors").textContent).not.toContain("Validate");
    expect(screen.queryByRole("button", { name: /Delete/ })).not.toBeInTheDocument();
  });

  it("validates, refreshes and shows details", async () => {
    mocked.imageModels.mockResolvedValue(list);
    mocked.validateImageModel.mockResolvedValue({ started: "new.safetensors" });
    mocked.rescanImageModels.mockResolvedValue(list);
    render(<ImageModelsPanel />);
    const card = await screen.findByTestId("model-new.safetensors");
    await userEvent.click(card.querySelector("button")!);
    await waitFor(() => expect(mocked.validateImageModel).toHaveBeenCalledWith("new.safetensors"));
    await userEvent.click(screen.getByRole("button", { name: /Refresh models/ }));
    await waitFor(() => expect(mocked.rescanImageModels).toHaveBeenCalled());
    await userEvent.click(screen.getAllByRole("button", { name: /Details/ })[1]);
    expect(screen.getByText(/not calibrated for this model/)).toBeInTheDocument();
  });

  it("shows a loading failure", async () => {
    mocked.imageModels.mockRejectedValue(new Error("Backend offline"));
    render(<ImageModelsPanel />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Backend offline");
  });
});
