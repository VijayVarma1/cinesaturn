// Markdown for the in-app document window: marked (GFM) + DOMPurify, heading ids like GitHub's, Mermaid blocks split
// out so the tutorial's diagram component can draw them, and search highlighting that never touches tags.
import DOMPurify from "dompurify";
import { marked } from "marked";

export type Heading = { id: string; text: string; depth: number };
export type Segment = { kind: "html"; html: string } | { kind: "mermaid"; source: string };

export function decodeEntities(s: string): string {
  return s.replace(/&(amp|lt|gt|quot|#39);/g, (_, e) => ({ amp: "&", lt: "<", gt: ">", quot: '"', "#39": "'" } as Record<string, string>)[e]);
}

export function slug(text: string): string {
  return text.toLowerCase().replace(/<[^>]+>/g, "").replace(/[`*_]/g, "")
    .replace(/[^\p{L}\p{N}\s-]/gu, "").trim().replace(/\s/g, "-");
}

export function escapeRe(s: string) { return s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"); }

/** Wrap matches of `q` in <mark>, only in text (never inside tags). */
export function highlight(html: string, q: string): string {
  if (!q.trim()) return html;
  const re = new RegExp(escapeRe(q.trim()), "gi");
  return html.split(/(<[^>]+>)/g).map((part) => (part.startsWith("<") ? part
    : part.replace(re, (m) => `<mark class="cf-doc-hit">${m}</mark>`))).join("");
}

/** Markdown → sanitised segments (text and Mermaid) and the headings for the contents list. */
export function renderMarkdown(md: string): { segments: Segment[]; headings: Heading[] } {
  const headings: Heading[] = [];
  const used = new Map<string, number>();
  const renderer = new marked.Renderer();
  renderer.heading = ({ tokens, depth }) => {
    const inner = marked.Parser.parseInline(tokens);
    const text = decodeEntities(inner.replace(/<[^>]+>/g, ""));
    let id = slug(text);
    const n = used.get(id) ?? 0;
    used.set(id, n + 1);
    if (n) id = `${id}-${n}`;
    headings.push({ id, text, depth });
    return `<h${depth} id="${id}">${inner}</h${depth}>`;
  };
  const segments: Segment[] = [];
  const parts = md.split(/```mermaid\r?\n([\s\S]*?)```/g);
  parts.forEach((part, i) => {
    if (i % 2 === 1) { segments.push({ kind: "mermaid", source: part.trim() }); return; }
    if (!part.trim()) return;
    const raw = marked.parse(part, { renderer, gfm: true, async: false }) as string;
    const html = DOMPurify.sanitize(raw, { ADD_ATTR: ["id"], FORBID_TAGS: ["style", "form", "input", "iframe"] });
    segments.push({ kind: "html", html });
  });
  return { segments, headings };
}

