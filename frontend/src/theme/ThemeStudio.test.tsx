import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";
import ThemeStudio from "./ThemeStudio";
import { BUILT_IN, loadState } from "./theme";

const html = () => document.documentElement;
beforeEach(() => {
  window.localStorage.clear();
  html().removeAttribute("style");
});

function open() {
  return render(<ThemeStudio open onClose={() => undefined} />);
}

describe("Theme & Colour Palette Studio", () => {
  it("lists the built-in themes in pages, with swatches drawn from each theme's own colours", async () => {
    const user = userEvent.setup();
    open();
    expect(screen.getByTestId("theme-count")).toHaveTextContent(`${BUILT_IN.length} built-in themes · 20 categories`);
    expect(screen.getByTestId("theme-results")).toHaveTextContent(`${BUILT_IN.length} themes`);
    const grid = screen.getByTestId("theme-grid");
    expect(grid.querySelectorAll("article")).toHaveLength(48);
    await user.click(screen.getByRole("button", { name: /Show 48 more/ }));
    expect(grid.querySelectorAll("article")).toHaveLength(96);
    const card = screen.getByTestId("theme-card-obsidian-black-champagne-gold");
    const mini = card.querySelector(".cf-th-mini") as HTMLElement;
    expect(mini.style.background).toBe("rgb(13, 12, 11)");
  });

  it("filters by search, category and appearance", async () => {
    const user = userEvent.setup();
    open();
    await user.type(screen.getByRole("searchbox", { name: "Search themes" }), "copper");
    expect(screen.getByTestId("theme-card-charcoal-copper")).toBeInTheDocument();
    await user.clear(screen.getByRole("searchbox", { name: "Search themes" }));
    await user.selectOptions(screen.getByRole("combobox", { name: "Category" }), "Neon");
    expect(screen.getByTestId("theme-results")).toHaveTextContent("10 themes");
    await user.selectOptions(screen.getByRole("combobox", { name: "Category" }), "all");
    await user.click(screen.getByRole("button", { name: "AMOLED" }));
    for (const a of screen.getByTestId("theme-grid").querySelectorAll("article")) expect(a.textContent).toContain("AMOLED");
  });

  it("previews on the whole app, cancels back, and applies and remembers the theme", async () => {
    const user = userEvent.setup();
    open();
    await user.click(screen.getByRole("button", { name: "Preview Slate & Cyan" }));
    expect(screen.getByTestId("theme-previewbar")).toHaveTextContent("Previewing Slate & Cyan");
    const accent = BUILT_IN.find((t) => t.id === "slate-cyan")!.tokens.accent;
    expect(html().style.getPropertyValue("--cf-accent")).toBe(accent);
    expect(loadState().active).toBe("cineforge-violet");
    await user.click(screen.getByRole("button", { name: "Cancel preview" }));
    expect(html().style.getPropertyValue("--cf-accent")).toBe("");

    await user.click(screen.getByRole("button", { name: "Apply Slate & Cyan" }));
    expect(html().style.getPropertyValue("--cf-accent")).toBe(accent);
    expect(loadState().active).toBe("slate-cyan");
    expect(loadState().recent[0]).toBe("slate-cyan");
    expect(screen.getByTestId("theme-active")).toHaveTextContent("Slate & Cyan");
    await user.click(screen.getByRole("button", { name: "Restore previous" }));
    expect(loadState().active).toBe("cineforge-violet");
    expect(html().style.getPropertyValue("--cf-accent")).toBe("");
  });

  it("shuffle previews a theme without applying it", async () => {
    const user = userEvent.setup();
    open();
    await user.click(screen.getByRole("button", { name: /Shuffle/ }));
    expect(screen.getByTestId("theme-previewbar")).toBeInTheDocument();
    expect(loadState().active).toBe("cineforge-violet");
  });

  it("keeps favourites and compares themes side by side", async () => {
    const user = userEvent.setup();
    open();
    await user.click(screen.getByRole("button", { name: "Favourite Deep Emerald & Mint" }));
    expect(loadState().favourites).toEqual(["deep-emerald-mint"]);
    await user.click(screen.getByRole("button", { name: "Compare Deep Emerald & Mint" }));
    await user.click(screen.getByRole("button", { name: "Compare Slate & Cyan" }));
    await user.click(screen.getByRole("button", { name: /Favourites \(1\)/ }));
    expect(screen.getByTestId("theme-results")).toHaveTextContent("1 theme");
    await user.click(screen.getByRole("button", { name: /Compare \(2\)/ }));
    const cmp = screen.getByTestId("theme-compare");
    expect(within(cmp).getByText("Deep Emerald & Mint")).toBeInTheDocument();
    expect(within(cmp).getByText("Slate & Cyan")).toBeInTheDocument();
    expect(within(cmp).getAllByText(/:1$/).length).toBeGreaterThanOrEqual(8);
  });

  it("builds a custom theme with HEX input, reports contrast problems without fixing them, saves and deletes it", async () => {
    const user = userEvent.setup();
    open();
    await user.click(screen.getByRole("button", { name: "Customise Midnight Purple & Lavender" }));
    const builder = screen.getByTestId("theme-builder");
    const hex = within(builder).getByRole("textbox", { name: "Text on buttons HEX" });
    const accent = (within(builder).getByRole("textbox", { name: "Primary accent / buttons HEX" }) as HTMLInputElement).value;
    await user.clear(hex);
    await user.type(hex, accent);
    const a11y = screen.getByTestId("theme-a11y");
    expect(a11y).toHaveTextContent("Text on buttons");
    expect(a11y).toHaveTextContent("Suggested:");
    expect((hex as HTMLInputElement).value).toBe(accent); // not changed silently
    await user.click(within(a11y).getAllByRole("button", { name: "Use suggestion" })[0]);
    expect(screen.getByTestId("theme-a11y")).toHaveTextContent("Every checked pair meets");
    await user.click(within(builder).getByRole("button", { name: /^Save$/ }));
    expect(loadState().custom).toHaveLength(1);
    expect(loadState().custom[0].name).toBe("Midnight Purple & Lavender (custom)");
    await user.click(within(builder).getByRole("button", { name: "Delete" }));
    expect(loadState().custom).toHaveLength(0);
  });

  it("built-in themes cannot be deleted", () => {
    open();
    expect(screen.queryByRole("button", { name: "Delete Slate & Cyan" })).not.toBeInTheDocument();
  });

  it("shows a live preview of interface elements, including all eight chart colours", () => {
    open();
    const live = screen.getByTestId("theme-live");
    expect(live.querySelectorAll(".cf-th-live-chart i")).toHaveLength(8);
    expect(within(live).getByRole("button", { name: "Disabled" })).toBeDisabled();
  });
});
