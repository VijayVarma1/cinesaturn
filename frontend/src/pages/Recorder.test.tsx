import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { Recorder } from "./VoiceStudio";

vi.mock("../api/voice", () => ({ voiceApi: {} }));

// Browser audio APIs do not exist in jsdom: these stand-ins follow the MediaRecorder / getUserMedia contracts.
class FakeRecorder {
  static last: FakeRecorder | null = null;
  state: "inactive" | "recording" | "paused" = "inactive";
  mimeType = "audio/webm";
  ondataavailable: ((e: { data: Blob }) => void) | null = null;
  onstop: (() => void) | null = null;
  constructor() { FakeRecorder.last = this; }
  start() { this.state = "recording"; }
  pause() { this.state = "paused"; }
  resume() { this.state = "recording"; }
  stop() { this.state = "inactive"; this.ondataavailable?.({ data: new Blob(["take"], { type: "audio/webm" }) }); this.onstop?.(); }
}
class FakeAudioContext {
  createAnalyser() { return { fftSize: 1024, getFloatTimeDomainData: (b: Float32Array) => b.fill(0.2) }; }
  createMediaStreamSource() { return { connect: () => undefined }; }
  decodeAudioData() { return Promise.resolve({ getChannelData: () => new Float32Array(480).fill(0.1) }); }
  close() { return Promise.resolve(); }
}

const getUserMedia = vi.fn();
const stop = vi.fn();
beforeEach(() => {
  getUserMedia.mockReset().mockResolvedValue({ getTracks: () => [{ stop }] });
  Object.defineProperty(navigator, "mediaDevices", { configurable: true, value: {
    getUserMedia,
    enumerateDevices: vi.fn().mockResolvedValue([{ kind: "audioinput", deviceId: "usb", label: "USB Mic" },
                                                 { kind: "videoinput", deviceId: "cam", label: "Camera" }]),
    addEventListener: vi.fn(), removeEventListener: vi.fn() } });
  vi.stubGlobal("MediaRecorder", FakeRecorder);
  vi.stubGlobal("AudioContext", FakeAudioContext);
  vi.stubGlobal("requestAnimationFrame", () => 1);
  vi.stubGlobal("cancelAnimationFrame", () => undefined);
  URL.createObjectURL = vi.fn(() => "blob:take");
  URL.revokeObjectURL = vi.fn();
  HTMLCanvasElement.prototype.getContext = vi.fn(() => ({ clearRect: vi.fn(), fillRect: vi.fn(), fillStyle: "" })) as never;
  Blob.prototype.arrayBuffer = function () { return Promise.resolve(new ArrayBuffer(8)); };
});
afterEach(() => vi.unstubAllGlobals());

describe("Guided trainer recorder", () => {
  it("lists only microphones and records with pause, resume, stop, playback and use", async () => {
    const onTake = vi.fn().mockResolvedValue(undefined);
    render(<Recorder onTake={onTake} />);
    expect(await screen.findByRole("option", { name: "USB Mic" })).toBeInTheDocument();
    expect(screen.queryByRole("option", { name: "Camera" })).toBeNull();
    await userEvent.selectOptions(screen.getByLabelText("Microphone"), "usb");
    await userEvent.click(screen.getByRole("button", { name: /Record/ }));
    expect(getUserMedia).toHaveBeenCalledWith(expect.objectContaining({ audio: expect.objectContaining({ deviceId: { exact: "usb" } }) }));
    expect(await screen.findByText(/^Recording/)).toBeInTheDocument();
    expect(screen.getByRole("meter", { name: "Input level" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Pause/ }));
    expect(screen.getByText(/^Paused/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Resume/ }));
    await userEvent.click(screen.getByRole("button", { name: /Stop/ }));
    expect(await screen.findByText(/^Recorded/)).toBeInTheDocument();
    expect(document.querySelector("audio")?.getAttribute("src")).toBe("blob:take");
    expect(stop).toHaveBeenCalled();                                  // the microphone is released after stopping
    await userEvent.click(screen.getByRole("button", { name: /Use this take/ }));
    expect(onTake).toHaveBeenCalledWith(expect.any(Blob));
    expect(screen.getByRole("button", { name: /Re-record/ })).toBeInTheDocument();
  });

  it("explains a refused microphone permission", async () => {
    getUserMedia.mockRejectedValue(new DOMException("denied", "NotAllowedError"));
    render(<Recorder onTake={vi.fn()} />);
    await userEvent.click(screen.getByRole("button", { name: /Record/ }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/refused/);
    expect(screen.getByRole("button", { name: /Record/ })).toBeEnabled();   // can try again
  });

  it("reports a missing microphone and keeps a take when saving fails", async () => {
    getUserMedia.mockRejectedValueOnce(new DOMException("none", "NotFoundError"));
    const onTake = vi.fn().mockRejectedValue(new Error("network down"));
    render(<Recorder onTake={onTake} />);
    await userEvent.click(screen.getByRole("button", { name: /Record/ }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/No microphone/);
    await userEvent.click(screen.getByRole("button", { name: /Record/ }));
    await act(async () => { FakeRecorder.last?.stop(); });
    await userEvent.click(await screen.findByRole("button", { name: /Use this take/ }));
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent(/kept here; try again/));
    expect(screen.getByRole("button", { name: /Use this take/ })).toBeInTheDocument();
  });
});
