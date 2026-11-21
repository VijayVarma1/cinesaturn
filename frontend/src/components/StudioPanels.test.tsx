import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { api } from "../api/client";
import type { CleanupReport, Diagnostics } from "../types";
import { CleanupPanel, DiagnosticsPanel, NetworkPolicyPanel, OperatingModePanel, RendererPanel } from "./StudioPanels";

vi.mock("../api/client", () => ({ api: { cleanupReport: vi.fn(), cleanupMove: vi.fn(), diagnostics: vi.fn() }, API_URL: "" }));
const mocked = vi.mocked(api);

const report: CleanupReport = {
  candidates: [
    { id: "a1", kind: "render_work", path: "renders/project_1/work_x", bytes: 2048, project_id: 1, reason: "temporary folder" },
    { id: "b2", kind: "comfyui_duplicate", path: "output/cineforge/img.png", bytes: 4096, project_id: null, reason: "copy" },
  ],
  by_kind: { render_work: { count: 1, bytes: 2048 }, comfyui_duplicate: { count: 1, bytes: 4096 } },
  total_bytes: 6144, comfyui_output: "output/cineforge", recycle_dir: "data/recycle", recycle_batches: [],
};

describe("Storage clean-up panel", () => {
  it("moves nothing until items are chosen and MOVE is typed", async () => {
    mocked.cleanupReport.mockResolvedValue(report);
    mocked.cleanupMove.mockResolvedValue({ batch: "20261121", moved: 1, bytes: 2048, skipped: [], manifest: "m.json" });
    render(<CleanupPanel />);
    expect(mocked.cleanupReport).not.toHaveBeenCalled();             // scanning is on request only
    await userEvent.click(screen.getByRole("button", { name: /Scan storage/ }));
    const move = await screen.findByRole("button", { name: /Move 0 item/ });
    expect(move).toBeDisabled();
    await userEvent.click(screen.getByLabelText("Select renders/project_1/work_x"));
    expect(screen.getByRole("button", { name: /Move 1 item/ })).toBeDisabled();
    await userEvent.type(screen.getByLabelText("Confirmation"), "MOVE");
    await userEvent.click(screen.getByRole("button", { name: /Move 1 item/ }));
    await waitFor(() => expect(mocked.cleanupMove).toHaveBeenCalledWith(["a1"], "MOVE"));
    expect(await screen.findByText(/Moved 1 item/)).toBeInTheDocument();
  });
});

describe("Diagnostics panel", () => {
  it("shows problems, engines, GPU and disk", async () => {
    const d: Diagnostics = {
      version: "0.14.0", checked_at: "", status: "attention", problems: ["comfyui is offline"],
      engines: [{ name: "ollama", kind: "ollama", status: "online", version: "0.9" }, { name: "comfyui", kind: "comfyui", status: "offline", version: null }],
      gpu: { state: "idle", detail: "", name: "RTX 3060", used_mib: 900, total_mib: 12288 },
      disk: { free_gb: 120, total_gb: 900, studio_gb: 14.2, low: false },
      recent: { failed_jobs_24h: 0, failed_ai_jobs_24h: 0, failed_renders_24h: 0, log_errors: 0, log_file: "cineforge.log" },
    };
    mocked.diagnostics.mockResolvedValue(d);
    render(<DiagnosticsPanel />);
    expect(await screen.findByText("Needs attention · v0.14.0")).toBeInTheDocument();
    expect(screen.getByText("comfyui is offline")).toBeInTheDocument();
    expect(screen.getByText(/RTX 3060 · coordinator idle · 900 \/ 12288 MiB/)).toBeInTheDocument();
    expect(screen.getByText(/120 GB free of 900 GB/)).toBeInTheDocument();
  });
});

describe("Desktop panels", () => {
  it("shows Standard Mode and which features need an optional runtime", async () => {
    vi.mocked(api).operatingMode = vi.fn().mockResolvedValue({
      configured: "auto", effective: "standard", reason: "No NVIDIA GPU detected.", offline: false,
      gpu: { present: false, reason: "No NVIDIA GPU detected." },
      capabilities: [
        { feature: "Projects, workflows, approvals, asset library", available: true, needs: "built in", reason: null },
        { feature: "Image generation", available: false, needs: "GPU Production Mode + ComfyUI", reason: "ComfyUI is not running or not installed." },
      ],
    });
    render(<OperatingModePanel />);
    expect(await screen.findByText("Standard Mode")).toBeInTheDocument();
    expect(screen.getByText(/ComfyUI is not running/)).toBeInTheDocument();
    expect(screen.getAllByText("Unavailable")).toHaveLength(1);
  });

  it("lists every connection and states that there is no telemetry", async () => {
    vi.mocked(api).networkPolicy = vi.fn().mockResolvedValue({
      offline_mode: true, allow_remote_providers: false, remote_enabled: 0, telemetry: "none", updates: "none (no automatic update checks)",
      frontend_external_resources: "none (fonts are bundled)", summary: "All enabled connections are on this computer.",
      connections: [{ name: "ollama", kind: "ollama", address: "http://127.0.0.1:11434", locality: "local", enabled: true, purpose: "AI runtime" }],
    });
    render(<NetworkPolicyPanel />);
    expect(await screen.findByText(/All enabled connections are on this computer\. Telemetry: none/)).toBeInTheDocument();
    expect(screen.getByText("http://127.0.0.1:11434")).toBeInTheDocument();
  });
});

describe("Renderer panel", () => {
  it("saves an FFmpeg path the user typed and shows the backend's verdict", async () => {
    vi.mocked(api).rendererHealth = vi.fn().mockResolvedValue({ available: false, path: null, configured: null, detail: "FFmpeg was not found." });
    vi.mocked(api).setFfmpegPath = vi.fn().mockResolvedValue({ available: true, path: "C:\\\\ffmpeg\\\\bin\\\\ffmpeg.exe", configured: "C:\\\\ffmpeg\\\\bin\\\\ffmpeg.exe", version: "ffmpeg version 8.1", detail: "Ready." });
    render(<RendererPanel />);
    expect(await screen.findByText("Not ready")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
    await userEvent.type(screen.getByLabelText("FFmpeg path"), "C:\\\\ffmpeg\\\\bin");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(vi.mocked(api).setFfmpegPath).toHaveBeenCalledWith("C:\\\\ffmpeg\\\\bin"));
    expect(await screen.findByText("Ready")).toBeInTheDocument();
  });
});
