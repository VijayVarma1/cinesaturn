import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import PiperPanel from "./PiperPanel";

const runtime = (state: string) => ({
  state, installed: state !== "not_installed", runtime_id: "piper-tts-1.9.0", piper_version: "1.9.0", onnxruntime: "1.32.0",
  python: "3.12.10", providers: ["CPUExecutionProvider"], validated_at: null, validation_error: null, update_available: false,
  path: "D:\\CineForgeData\\data\\piper\\runtime", root: "D:\\CineForgeData\\data\\piper", size_bytes: 200 * 2 ** 20,
  problems: [], execution: "CPU (onnxruntime CPUExecutionProvider); does not use the GPU", download_bytes: 76 * 2 ** 20,
  legacy_exe: null, licence: { engine: "piper-tts", licence: "GPL-3.0-or-later", source: "https://github.com/OHF-Voice/piper1-gpl", licence_url: "", note: "" },
});
const voice = {
  key: "en_GB-alba-medium", name: "alba", quality: "medium", language_code: "en_GB", language_family: "en", region: "GB",
  language_name: "English", language_native: "English", country: "Great Britain", speakers: 1, size_bytes: 63 * 2 ** 20,
  sample_rate: 22050, state: "ready", selectable: true, missing_files: [], sha256: { "a.onnx": "abc" },
  validation: { ok: true, at: "2026-12-11T12:00:00", seconds: 1.2 },
  licence: { id: "CC BY", text: "* License: https://creativecommons.org/licenses/by/4.0/", url: "https://creativecommons.org/licenses/by/4.0/",
    source: "MODEL_CARD", status: "recognised", commercial_use: true, attribution_required: true, share_alike: false,
    redistribution: "allowed under the same licence", note: "Commercial use allowed with credit to the dataset." },
};

let calls: { url: string; method: string }[] = [];
let state = "not_installed";
let voices: unknown[] = [];
beforeEach(() => {
  calls = [];
  state = "not_installed";
  voices = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    calls.push({ url, method: init?.method ?? "GET" });
    const path = url.replace(/^.*\/api\/piper/, "");
    let body: unknown = {};
    if (path === "") body = { runtime: runtime(state), task: {}, voices, voices_ready: voices.length, voices_bytes: 0,
      catalogue: { fetched_at: "2026-12-11T10:00:00", count: 2, source: "https://huggingface.co/rhasspy/piper-voices" }, network_note: "Downloads only on request." };
    else if (path.startsWith("/catalogue?")) body = { fetched_at: "x", source: "s", total: 2, qualities: ["low", "medium"],
      languages: [{ code: "en_GB", name: "English", country: "Great Britain" }, { code: "hi_IN", name: "Hindi", country: "India" }],
      voices: [{ ...voice, installed: voices.length > 0 }, { ...voice, key: "hi_IN-pratham-medium", name: "pratham", language_name: "Hindi", country: "India", installed: false }] };
    else if (path === "/runtime/install") { state = "ready"; body = { state: "running" }; }
    else if (path.startsWith("/voices/") && path.endsWith("/install")) { voices = [voice]; body = { state: "running" }; }
    return new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } });
  }));
});
afterEach(() => vi.unstubAllGlobals());

describe("Settings → Piper text-to-speech", () => {
  it("explains what Piper is, installs the runtime only on request, and shows CPU execution", async () => {
    const user = userEvent.setup();
    render(<PiperPanel />);
    expect(await screen.findByText("Not installed")).toBeInTheDocument();
    expect(screen.getByText(/Piper is not voice cloning/)).toBeInTheDocument();
    expect(calls.some((c) => c.method === "POST")).toBe(false);
    await user.click(screen.getByRole("button", { name: /Install Piper/ }));
    expect(calls.some((c) => c.url.endsWith("/api/piper/runtime/install") && c.method === "POST")).toBe(true);
    expect(await screen.findByText("Ready")).toBeInTheDocument();
    expect(screen.getAllByText(/does not use the GPU/).length).toBeGreaterThan(0);
  });

  it("lists the catalogue with filters and installs one chosen voice", async () => {
    const user = userEvent.setup();
    state = "ready";
    render(<PiperPanel />);
    const row = await screen.findByTestId("piper-cat-hi_IN-pratham-medium");
    expect(row).toHaveTextContent("Hindi");
    await user.selectOptions(screen.getByRole("combobox", { name: "Piper language" }), "hi_IN");
    await waitFor(() => expect(calls.some((c) => c.url.includes("language=hi_IN"))).toBe(true));
    await user.click(within(screen.getByTestId("piper-cat-en_GB-alba-medium")).getByRole("button", { name: /Install/ }));
    expect(calls.filter((c) => c.method === "POST").map((c) => c.url.replace(/^.*\/api\/piper/, ""))).toEqual(["/voices/en_GB-alba-medium/install"]);
    const installed = await screen.findByTestId("piper-voice-en_GB-alba-medium");
    expect(installed).toHaveTextContent("22050 Hz");
    await user.click(within(installed).getByRole("button", { name: "Details" }));
    expect(installed).toHaveTextContent("Commercial use");
    expect(installed).toHaveTextContent("allowed");
    expect(installed).toHaveTextContent("Recognised from the voice's MODEL_CARD");
  });
});
