import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import AboutMenu from "./AboutMenu";
import DocViewer from "./DocViewer";
import DashboardMetrics from "./DashboardMetrics";
import { renderMarkdown } from "./markdown";

const README = `# CineForge AI Studio

Intro with a [web link](https://example.org/page) and a [doc link](docs/ARCHITECTURE.md#2-start-up).

## 1. What CineForge is

Searchable studio text. Studio again.

<script>alert(1)</script>

## 2. Install

\`\`\`mermaid
flowchart LR
  A --> B
\`\`\`
`;
const ARCH = "# Architecture\n\n## 2. Start-up\n\nStart-up details.\n";
const CREDITS = {
  title: "Acknowledgements & Credits", updated: "2026-12-15", about: "Inventory.", appreciation: ["Thank you to everyone."],
  categories: [{ id: 1, name: "AI model creators and researchers" }, { id: 3, name: "Runtime and infrastructure maintainers" }],
  components: [
    { name: "Qwen3 14B", category: 1, author: "Qwen team, Alibaba Cloud", url: "https://ollama.com/library/qwen3:14b", version: "14b",
      licence: "Apache-2.0", attribution: "", commercial: "Allowed", redistribution: "Not bundled", used_for: "Writing",
      verification: { status: "verified", source: "licence file" } },
    { name: "ComfyUI", category: 3, author: "comfyanonymous", url: "", version: "0.46.0", licence: "GPL-3.0", attribution: "",
      commercial: "", redistribution: "Not bundled", used_for: "Images", verification: { status: "recorded", source: "records" } },
  ],
};
let calls: string[] = [];
beforeEach(() => {
  calls = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    calls.push(url);
    let body: unknown = {};
    if (url.includes("/api/docs/file")) {
      const path = decodeURIComponent(url.split("path=")[1]);
      body = { path, title: path, markdown: path === "README.md" ? README : ARCH, bytes: 1, modified: 0 };
    } else if (url.includes("/api/docs/credits")) body = CREDITS;
    else if (url.includes("/api/system/summary")) body = { projects: 3, projects_active: 2, scenes: 14, images: 40,
      images_approved: 31, video_clips: 6, audio_files: 9, ai_jobs_succeeded: 120, final_renders: 2, designs: 4, design_exports: 7 };
    else if (url.includes("/api/system/storage")) body = { data_dir: "D:\\x", data_bytes: 5 * 1024 ** 3, data_files: 10,
      backup_dir: "D:\\b", backup_bytes: 0, drive_total: 100, drive_free: 50 * 1024 ** 3, drive_used_percent: 42.5, low_space: false, projects: [] };
    return new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } });
  }));
  Element.prototype.scrollIntoView = vi.fn();
});
afterEach(() => vi.unstubAllGlobals());

describe("About menu", () => {
  it("has exactly three destinations, keyboard navigation, Escape and outside-click closing", async () => {
    const user = userEvent.setup();
    const onOpen = vi.fn();
    render(<div><AboutMenu onOpen={onOpen} /><p>outside</p></div>);
    const button = screen.getByRole("button", { name: "About CineForge" });
    await user.click(button);
    const items = within(screen.getByRole("menu")).getAllByRole("menuitem");
    expect(items.map((i) => i.querySelector("strong")?.textContent)).toEqual(["README", "Architecture", "Acknowledgements & Credits"]);
    expect(items[0]).toHaveFocus();
    await user.keyboard("{ArrowDown}");
    expect(items[1]).toHaveFocus();
    await user.keyboard("{End}");
    expect(items[2]).toHaveFocus();
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("menu")).toBeNull();
    expect(button).toHaveFocus();
    await user.click(button);
    fireEvent.mouseDown(screen.getByText("outside"));
    expect(screen.queryByRole("menu")).toBeNull();
    await user.click(button);
    await user.click(screen.getByRole("menuitem", { name: /Architecture/ }));
    expect(onOpen).toHaveBeenCalledWith("architecture");
  });
});

describe("Markdown rendering", () => {
  it("sanitises, gives headings ids and splits out Mermaid", () => {
    const r = renderMarkdown(README);
    expect(r.headings.map((h) => h.id)).toEqual(["cineforge-ai-studio", "1-what-cineforge-is", "2-install"]);
    expect(r.segments.some((s) => s.kind === "mermaid" && s.source.startsWith("flowchart LR"))).toBe(true);
    expect(r.segments.map((s) => (s.kind === "html" ? s.html : "")).join("")).not.toContain("<script");
    const amp = renderMarkdown("## 8b. Theme & Colour Palette Studio\n");
    expect(amp.headings[0]).toMatchObject({ id: "8b-theme--colour-palette-studio", text: "8b. Theme & Colour Palette Studio" });
  });
});

describe("Document window", () => {
  it("shows the real README with contents and search, follows document links, never opens web pages", async () => {
    const user = userEvent.setup();
    const onClose = vi.fn();
    render(<DocViewer request={{ kind: "md", path: "README.md" }} onClose={onClose} />);
    const win = await screen.findByRole("dialog", { name: "Document: README" });
    expect(await within(win).findByRole("heading", { name: "1. What CineForge is" })).toBeInTheDocument();
    expect(calls.some((u) => u.includes("/api/docs/file?path=README.md"))).toBe(true);
    expect(within(win).getByRole("navigation", { name: "Contents" })).toHaveTextContent("2. Install");
    await user.type(within(win).getByLabelText("Search in this document"), "studio");
    expect(within(win).getByRole("status")).toHaveTextContent(/of [2-9]/);
    expect(win.querySelectorAll("mark.cf-doc-hit").length).toBeGreaterThanOrEqual(2);

    await user.click(within(win).getByRole("link", { name: "web link" }));
    const notice = within(win).getByRole("alert");
    expect(notice).toHaveTextContent("https://example.org/page");
    await user.click(within(notice).getByRole("button", { name: /Copy/ }));
    expect(await navigator.clipboard.readText()).toBe("https://example.org/page");

    await user.click(within(win).getByRole("link", { name: "doc link" }));
    await waitFor(() => expect(calls.some((u) => u.includes("docs%2FARCHITECTURE.md"))).toBe(true));
    expect(await screen.findByRole("dialog", { name: "Document: Architecture" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Back" }));
    expect(await screen.findByRole("dialog", { name: "Document: README" })).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Maximise" }));
    expect(screen.getByRole("dialog")).toHaveClass("max");
    await user.click(screen.getByRole("button", { name: "Minimise" }));
    await user.click(screen.getByRole("button", { name: /Restore document window: README/ }));
    await user.click(screen.getByRole("button", { name: "Close document window" }));
    expect(onClose).toHaveBeenCalled();
  });

  it("builds Acknowledgements & Credits from the inventory, with verification shown", async () => {
    const user = userEvent.setup();
    render(<DocViewer request={{ kind: "credits" }} onClose={() => undefined} />);
    expect(await screen.findByText("Thank you to everyone.")).toBeInTheDocument();
    expect(screen.getByText("Qwen3 14B")).toBeInTheDocument();
    expect(screen.getByText(/from CineForge's licence records/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Runtime and infrastructure maintainers/ }));
    expect(screen.queryByText("Qwen3 14B")).toBeNull();
    expect(screen.getByText("ComfyUI")).toBeInTheDocument();
  });
});

describe("Dashboard", () => {
  it("shows only counted figures and real storage", async () => {
    render(<DashboardMetrics refreshKey={0} />);
    const grid = screen.getByTestId("dashboard-metrics");
    expect(await within(grid).findByText("14")).toBeInTheDocument();
    expect(within(grid).getByText("31 approved")).toBeInTheDocument();
    expect(within(grid).getByText("5.0 GB")).toBeInTheDocument();
    expect(within(grid).queryByText("00")).toBeNull();
  });
});
