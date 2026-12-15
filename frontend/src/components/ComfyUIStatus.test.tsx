import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { api } from "../api/client";
import type { ComfyUIStatus } from "../types";
import { ComfyUIPanel, ComfyUIStatusBar } from "./ComfyUIStatus";

vi.mock("../api/client", () => ({
  api: { comfyuiStatus: vi.fn(), comfyuiStart: vi.fn(), comfyuiStop: vi.fn(), comfyuiSettings: vi.fn() },
  API_URL: "",
}));
const mocked = vi.mocked(api);

function st(over: Partial<ComfyUIStatus>): ComfyUIStatus {
  return { state: "offline", managed: false, detail: null, error: null, url: "http://127.0.0.1:8188", port: 8188, auto_start: true,
    startup_timeout_seconds: 240, comfyui_dir: "G:\\cf\\ai-engine\\ComfyUI", python: "C:\\envs\\cineforge-ai\\python.exe",
    python_source: "conda environment 'cineforge-ai'", log: "G:\\data\\logs\\comfyui.log", ...over };
}

afterEach(() => { vi.useRealTimers(); vi.clearAllMocks(); });

describe("ComfyUI status", () => {
  it("shows Starting, keeps polling, then reports Online and tells the studio", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    mocked.comfyuiStatus
      .mockResolvedValueOnce(st({ state: "starting", managed: true, detail: "Starting ComfyUI..." }))
      .mockResolvedValue(st({ state: "online", managed: true, version: "0.46.0" }));
    const onOnline = vi.fn();
    render(<ComfyUIStatusBar onOnline={onOnline} />);
    expect(await screen.findByText(/ComfyUI: Starting/)).toBeInTheDocument();
    expect(screen.getByText(/other studios stay available/)).toBeInTheDocument();
    await vi.advanceTimersByTimeAsync(3100);
    expect(await screen.findByText(/ComfyUI: Online · 0.46.0 · started by Cinesaturn/)).toBeInTheDocument();
    await waitFor(() => expect(onOnline).toHaveBeenCalledTimes(1));
  });

  it("explains a failed start, shows the log and offers to try again", async () => {
    mocked.comfyuiStatus
      .mockResolvedValueOnce(st({ state: "failed", error: "ComfyUI exited during start-up (exit code 1).", log_tail: "ModuleNotFoundError: No module named 'torch'" }))
      .mockResolvedValue(st({ state: "starting", managed: true }));
    mocked.comfyuiStart.mockResolvedValue(st({ state: "starting", managed: true }));
    render(<ComfyUIStatusBar />);
    expect(await screen.findByText(/exit code 1/)).toBeInTheDocument();
    expect(screen.getByText(/No module named 'torch'/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Try again/ }));
    expect(mocked.comfyuiStart).toHaveBeenCalledTimes(1);
    expect(await screen.findByText(/ComfyUI: Starting/)).toBeInTheDocument();
  });

  it("labels a ComfyUI started outside Cinesaturn as external", async () => {
    mocked.comfyuiStatus.mockResolvedValue(st({ state: "online", managed: false }));
    render(<ComfyUIStatusBar />);
    expect(await screen.findByText(/Online · external/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Start ComfyUI/ })).not.toBeInTheDocument();
  });

  it("offers Start only when the folder is known", async () => {
    mocked.comfyuiStatus.mockResolvedValue(st({ state: "offline", comfyui_dir: null, detail: "ComfyUI is not set up: choose its folder in Settings -> Image engine." }));
    render(<ComfyUIStatusBar />);
    expect(await screen.findByText(/choose its folder/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Start ComfyUI/ })).not.toBeInTheDocument();
  });

  it("Settings: automatic start can be switched off; Stop appears only for a ComfyUI that Cinesaturn started", async () => {
    mocked.comfyuiStatus.mockResolvedValue(st({ state: "online", managed: true }));
    mocked.comfyuiSettings.mockResolvedValue(st({ state: "online", managed: true, auto_start: false }));
    mocked.comfyuiStop.mockResolvedValue({ stopped: true, status: st({}) });
    render(<ComfyUIPanel />);
    await userEvent.click(await screen.findByRole("checkbox", { name: /Start ComfyUI automatically/ }));
    await waitFor(() => expect(mocked.comfyuiSettings).toHaveBeenCalledWith({ auto_start: false }));
    await userEvent.click(screen.getByRole("button", { name: /Stop ComfyUI \(started by Cinesaturn\)/ }));
    expect(mocked.comfyuiStop).toHaveBeenCalledTimes(1);
  });

  it("Settings: no Stop button for an external ComfyUI", async () => {
    mocked.comfyuiStatus.mockResolvedValue(st({ state: "online", managed: false }));
    render(<ComfyUIPanel />);
    expect(await screen.findByText(/Online · external/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Stop ComfyUI/ })).not.toBeInTheDocument();
  });
});
