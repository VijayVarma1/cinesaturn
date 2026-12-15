import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { api } from "../api/client";
import type { StoragePlan, StorageSetupState } from "../types";
import { StorageSetup } from "./StorageSetup";

vi.mock("../api/client", () => ({
  api: { storageSetup: vi.fn(), storageSetupPlan: vi.fn(), storageSetupDecide: vi.fn() },
  API_URL: "",
}));
const mocked = vi.mocked(api);

function state(over: Partial<StorageSetupState> = {}): StorageSetupState {
  return {
    root: "C:\\Users\\x\\AppData\\Local\\CineForgeStudio", source: "default",
    existing: { existing: false, reasons: [], projects: 0 }, decision: null, show_prompt: true,
    recommendation: {
      root: "E:\\CineForgeData", same_as_current: false, reason: "Drive E: has 800 GB free and is not the Windows system drive.",
      drives: [{ drive: "C:", path: "C:\\", free_gb: 40, total_gb: 250, system: true }, { drive: "E:", path: "E:\\", free_gb: 800, total_gb: 1000, system: false }],
      categories: [{ key: "studio", label: "Studio data", media: "SSD preferred", movable: "yes - relocate", note: "Everything Cinesaturn writes." }],
    },
    ...over,
  };
}

const plan: StoragePlan = {
  source: "C:\\Users\\x\\AppData\\Local\\CineForgeStudio", destination: "E:\\CineForgeData", files: 12, bytes: 4096, gb: 0,
  free_gb: 800, estimate_seconds: 5, estimate_note: "Estimate only.", excluded: ["runtime", "temp"],
  checks: [{ ok: true, text: "800 GB free; 0.5 GB needed" }], ready: true,
  backup: "Create a studio backup first.", validation: "SHA-256 of every file.", rollback: "cineforge-backend rollback-location",
  command: 'cineforge-backend relocate --to "E:\\CineForgeData"', how: "Close Cinesaturn first.",
};

beforeEach(() => vi.clearAllMocks());

describe("Storage recommendations", () => {
  it("is not shown on the Dashboard of an existing installation", async () => {
    mocked.storageSetup.mockResolvedValue(state({ show_prompt: false, existing: { existing: true, reasons: ["2 project(s) in the database"], projects: 2 } }));
    const { container } = render(<StorageSetup mode="prompt" />);
    await waitFor(() => expect(mocked.storageSetup).toHaveBeenCalled());
    expect(container).toBeEmptyDOMElement();
  });

  it("explains the recommendation to a new installation and skipping changes nothing", async () => {
    mocked.storageSetup.mockResolvedValue(state());
    mocked.storageSetupDecide.mockResolvedValue({
      decision: { decision: "skip", target: null, at: "2026-12-16T00:00:00Z", root_at_decision: "C:", moved: false },
      plan: null, state: state({ show_prompt: false }),
    });
    render(<StorageSetup mode="prompt" />);
    expect(await screen.findByText(/Where should Cinesaturn keep your work/)).toBeInTheDocument();
    expect(screen.getByText(/800 GB free and is not the Windows system drive/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Skip for now" }));
    await waitFor(() => expect(mocked.storageSetupDecide).toHaveBeenCalledWith("skip", undefined));
    expect(mocked.storageSetupPlan).not.toHaveBeenCalled();
    expect(await screen.findByText(/Nothing was changed|stay as they are/)).toBeInTheDocument();
  });

  it("shows a migration confirmation before recording a move, and records without moving", async () => {
    mocked.storageSetup.mockResolvedValue(state());
    mocked.storageSetupPlan.mockResolvedValue(plan);
    mocked.storageSetupDecide.mockResolvedValue({
      decision: { decision: "accept", target: "E:\\CineForgeData", at: "2026-12-16T00:00:00Z", root_at_decision: "C:", moved: false },
      plan, state: state({ show_prompt: false }),
    });
    render(<StorageSetup mode="settings" />);
    await userEvent.click(await screen.findByRole("button", { name: /Accept recommended/ }));
    const dialog = await screen.findByRole("dialog", { name: "Confirm storage move" });
    expect(dialog).toHaveTextContent("From:");
    expect(dialog).toHaveTextContent("Rollback:");
    expect(dialog).toHaveTextContent("Validation:");
    expect(mocked.storageSetupDecide).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole("button", { name: "Record this choice" }));
    await waitFor(() => expect(mocked.storageSetupDecide).toHaveBeenCalledWith("accept", "E:\\CineForgeData"));
    expect(await screen.findByText(/Nothing has been moved yet/)).toBeInTheDocument();
    expect(screen.getByText(plan.command)).toBeInTheDocument();
  });

  it("blocks recording when a check fails", async () => {
    mocked.storageSetup.mockResolvedValue(state());
    mocked.storageSetupPlan.mockResolvedValue({ ...plan, ready: false, checks: [{ ok: false, text: "The drive is not available." }] });
    render(<StorageSetup mode="settings" />);
    await userEvent.type(await screen.findByLabelText("Custom folder"), "Z:\\Studio");
    await userEvent.click(screen.getByRole("button", { name: /Check custom location/ }));
    expect(await screen.findByText("The drive is not available.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Record this choice" })).toBeDisabled();
  });

  it("keeps the current locations on request", async () => {
    mocked.storageSetup.mockResolvedValue(state({ existing: { existing: true, reasons: ["storage root chosen earlier (saved location)"], projects: 0 }, show_prompt: false }));
    mocked.storageSetupDecide.mockResolvedValue({
      decision: { decision: "keep", target: null, at: "2026-12-16T00:00:00Z", root_at_decision: "D:", moved: false },
      plan: null, state: state({ show_prompt: false }),
    });
    render(<StorageSetup mode="settings" />);
    expect(await screen.findByText(/This is an existing installation/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Keep current locations" }));
    await waitFor(() => expect(mocked.storageSetupDecide).toHaveBeenCalledWith("keep", undefined));
    expect(await screen.findByText(/Kept the current locations/)).toBeInTheDocument();
  });
});
