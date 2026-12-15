import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import PosterStudio from "./PosterStudio";

class RO { observe() {} disconnect() {} unobserve() {} }

const options = {
  categories: [{ id: "event", name: "Event poster" }, { id: "safety", name: "Safety awareness" }],
  styles: [{ id: "cinematic", name: "Cinematic", prompt: "cinematic" }],
  quality_levels: [{ id: "sd", name: "SD", scale: 1, method: "native", note: "Native." },
    { id: "ultra_hd", name: "Ultra HD", scale: 4, method: "realesrgan", note: "Upscaled 4x." }],
  formats: [{ id: "poster_2x3", group: "digital", name: "Poster 2:3 portrait", width: 2000, height: 3000, dpi: null, bleed_px: 0, safe_px: 80 },
    { id: "a4_p", group: "print", name: "A4 portrait", width: 2550, height: 3578, dpi: 300, bleed_px: 35, safe_px: 59, mm: [210, 297] }],
  fonts: [{ family: "Poppins", style: "sans", weights: [400, 700], licence: "OFL-1.1", author: "x" },
    { family: "Noto Sans", style: "sans", weights: [400, 700], licence: "OFL-1.1", author: "x" }],
  languages: [{ code: "hi", name: "Hindi" }], roles: ["headline", "cta", "other"],
  models: [{ key: "jug.safetensors", name: "Juggernaut XL", status: "Ready", selectable: true, default: true }],
  profiles: [{ key: "gpu_production", label: "GPU production", description: "", default: true }],
  upscaler: { name: "Real-ESRGAN x4plus", licence: "BSD-3-Clause", file: "RealESRGAN_x4plus.pth", source: "" },
  brief_fields: ["headline", "cta", "date_time", "visual_description"], storage: { folder: "D:\\CineForgeData\\data\\design", files: 0, bytes: 0 },
};
const doc = { version: 1, canvas: { width: 2000, height: 3000, dpi: null, bleed: 0, safe: 80, background: "#14161c" }, layers: [
  { id: "h1", type: "text", name: "Headline", x: 100, y: 100, w: 1800, h: 300, rotation: 0, opacity: 1, hidden: false, locked: false,
    text: { content: "सुरक्षा पहले", role: "headline", family: "Poppins", weight: 700, size: 160, color: "#ffffff", align: "center",
      valign: "top", line_height: 1.1, letter_spacing: 0, shadow: null, outline: null, required: true } }] };
const version = { id: 5, number: 1, label: "", status: "candidate", digest: "d", review_note: "",
  qa: { counts: { error: 2, warning: 0, info: 1 }, passed: false, findings: [] }, document: doc, preview: null, created_at: null, reviewed_at: null };
const design = (extra = {}) => ({ id: 7, title: "Safety week", category: "safety", project_id: null, format_id: "poster_2x3", quality: "sd",
  style: null, status: "draft", width: 2000, height: 3000, dpi: null, updated_at: null, brief: { request: "" }, document: doc, project: null,
  artworks: [], versions: [], exports: [], plan: { level: "sd", level_name: "SD", native: [832, 1216], scale: 1, final: [832, 1216], label: "native" },
  ...extra });

let calls: { url: string; method: string; body: unknown }[] = [];
let designs: unknown[] = [];
let current = design();
beforeEach(() => {
  calls = []; designs = []; current = design();
  vi.stubGlobal("ResizeObserver", RO);
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    const body = init?.body && typeof init.body === "string" ? JSON.parse(init.body) : null;
    calls.push({ url, method, body });
    const path = url.replace(/^.*\/api\/design/, "");
    let out: unknown = {};
    let status = 200;
    if (path === "/options") out = options;
    else if (path === "" && method === "GET") out = designs;
    else if (path === "" && method === "POST") { out = current; status = 201; }
    else if (path === "/7" && method === "GET") out = current;
    else if (path === "/7" && method === "PATCH") out = current;
    else if (path === "/7/preview") out = { svg: '<svg xmlns="http://www.w3.org/2000/svg" width="2000" height="3000"><rect width="2000" height="3000"/></svg>',
      layouts: { h1: { width: 900, height: 180, overflow: false, overflow_reason: "", missing: "", fallback: "", fonts_used: [], ink: null, lines: [] } } };
    else if (path === "/brief") out = { job_id: "j1" };
    else if (path === "/brief/j1") out = { state: "succeeded", brief: { headline: "Safety first", cta: "", date_time: "", visual_description: "factory" },
      removed: [{ field: "date_time", value: "20 Jan 2027", reason: "the number 20 is not in your request" }] };
    else if (path === "/7/versions/5/review") { out = { ...version, status: "approved" }; current = design({ versions: [{ ...version, status: "approved" }] }); }
    return new Response(JSON.stringify(out), { status, headers: { "Content-Type": "application/json" } });
  }));
});
afterEach(() => { vi.unstubAllGlobals(); vi.useRealTimers(); });

describe("Poster & Banner Studio", () => {
  it("creates a design from a format and opens the editor with the live preview", async () => {
    const user = userEvent.setup();
    render(<PosterStudio projects={[{ id: 3, title: "Plant safety film" } as never]} />);
    expect(await screen.findByText(/No designs yet/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /New design/ }));
    const form = screen.getByLabelText("New design");
    await user.type(within(form).getByLabelText("Title"), "Safety week");
    await user.selectOptions(within(form).getByLabelText("Category"), "safety");
    expect(within(form).getByText(/2000 × 3000 px/)).toBeInTheDocument();
    await user.click(within(form).getByRole("button", { name: /Create/ }));
    const created = calls.find((c) => c.method === "POST" && c.url.endsWith("/api/design"));
    expect(created?.body).toMatchObject({ title: "Safety week", category: "safety", format_id: "poster_2x3", quality: "sd" });
    expect(await screen.findByLabelText("Design Safety week")).toBeInTheDocument();
    await waitFor(() => expect(calls.some((c) => c.url.endsWith("/7/preview"))).toBe(true));
    expect(screen.getByLabelText("Layer Headline")).toBeInTheDocument();
  });

  it("shows facts the brief guard removed instead of using them", async () => {
    const user = userEvent.setup();
    designs = [{ id: 7, title: "Safety week", category: "safety", width: 2000, height: 3000, dpi: null, latest_version: null }];
    render(<PosterStudio projects={[]} />);
    await user.click(await screen.findByRole("listitem"));
    const brief = await screen.findByLabelText("Design brief");
    await user.type(within(brief).getByLabelText("Your request"), "Safety poster for our plant");
    await user.click(within(brief).getByRole("button", { name: /Draft brief with AI/ }));
    expect(await within(brief).findByText(/Removed \(not in your request\)/, {}, { timeout: 4000 })).toBeInTheDocument();
    expect(within(brief).getByText(/20 Jan 2027/)).toBeInTheDocument();
    expect(within(brief).getByLabelText("Headline")).toHaveValue("Safety first");
  });

  it("asks for confirmation before approving a version with check errors", async () => {
    const user = userEvent.setup();
    designs = [{ id: 7, title: "Safety week", category: "safety", width: 2000, height: 3000, dpi: null }];
    current = design({ versions: [version] });
    render(<PosterStudio projects={[]} />);
    await user.click(await screen.findByRole("listitem"));
    await user.click(await screen.findByRole("tab", { name: "Versions" }));
    const panel = screen.getByLabelText("Versions");
    await user.click(within(panel).getByRole("button", { name: /Approve/ }));
    expect(calls.some((c) => c.url.includes("/review"))).toBe(false);
    expect(within(panel).getByText(/has 2 check error/)).toBeInTheDocument();
    await user.click(within(panel).getByRole("button", { name: /I have checked them/ }));
    const review = calls.find((c) => c.url.includes("/review"));
    expect(review?.body).toMatchObject({ decision: "approve", acknowledge_qa: true });
  });
});
