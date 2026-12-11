import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("mermaid", () => ({ default: { initialize: vi.fn(), render: vi.fn(async () => ({ svg: "<svg></svg>" })) } }));
vi.mock("../api/client", () => {
  const known: Record<string, () => Promise<unknown>> = {
    listProjects: () => Promise.resolve([]),
    listWorkflows: () => Promise.resolve([]),
  };
  const api = new Proxy({}, { get: (_t, key: string) => known[key] ?? (() => new Promise(() => {})) });
  return { api, API_URL: "" };
});

import App from "../App";
import { initTheme, loadState } from "./theme";

beforeEach(() => {
  window.localStorage.clear();
  document.documentElement.removeAttribute("style");
});

describe("Theme Studio in the app shell", () => {
  it("sits in the toolbar immediately before Tutorial and opens without leaving the page", async () => {
    const user = userEvent.setup();
    render(<App />);
    const header = document.querySelector(".top-actions") as HTMLElement;
    const buttons = within(header).getAllByRole("button");
    const palette = within(header).getByRole("button", { name: "Theme & Colour Palette Studio" });
    const tutorial = within(header).getByRole("button", { name: "Help & Tutorial" });
    expect(buttons.indexOf(palette) + 1).toBe(buttons.indexOf(tutorial));

    await user.click(document.querySelector('[data-tutorial="nav-settings"]') as HTMLElement);
    const crumb = document.querySelector(".breadcrumb")?.textContent;
    await user.click(palette);
    expect(screen.getByRole("dialog", { name: "Theme & Colour Palette Studio" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Apply Deep Emerald & Mint" }));
    expect(document.documentElement.style.getPropertyValue("--cf-bg-app")).not.toBe("");
    await user.click(screen.getByRole("button", { name: "Close theme studio" }));
    expect(document.querySelector(".breadcrumb")?.textContent).toBe(crumb);
    expect(loadState().active).toBe("deep-emerald-mint");
  });

  it("re-applies the saved theme at start-up", () => {
    window.localStorage.setItem("cineforge.theme.v1", JSON.stringify({ active: "amoled-violet" }));
    initTheme();
    expect(document.documentElement.style.getPropertyValue("--cf-bg-app")).toBe("#000000");
    expect(document.documentElement.dataset.cfMode).toBe("amoled");
  });
});
