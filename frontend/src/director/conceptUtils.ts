// Helpers for AI Director concept versions: field list, text forms and a word-level diff for comparing versions.
import type { ConceptContent, ConceptVersion, ConceptVersionSource } from "../types";

export const CONCEPT_FIELDS: { key: keyof ConceptContent; label: string }[] = [
  { key: "title", label: "Title" },
  { key: "logline", label: "Summary (logline)" },
  { key: "synopsis", label: "Narrative" },
  { key: "tone", label: "Tone" },
  { key: "visual_style", label: "Visual style" },
  { key: "structure", label: "Structure" },
  { key: "key_scenes", label: "Key scenes" },
  { key: "characters", label: "Characters" },
  { key: "brief_alignment", label: "Fit with the brief" },
  { key: "risks", label: "Risks and open questions" },
];

export const SOURCE_LABELS: Record<ConceptVersionSource, string> = {
  ai_generated: "AI-generated",
  user_edited: "User-edited",
  ai_refined: "AI-refined",
  ai_regenerated: "AI-regenerated",
  duplicated: "Duplicated",
  restored: "Restored",
};

export const REFINE_SUGGESTIONS = [
  "Make the story more emotional.",
  "Add a stronger central character.",
  "Introduce a meaningful conflict.",
  "Make the story more realistic.",
  "Reduce unnecessary narration.",
  "Make the ending more impactful.",
  "Rewrite the concept for a five-minute film.",
  "Keep the storyline but improve the narrative structure.",
];

/** One field of a concept as plain text (lists one item per line), the same form the backend compares. */
export function fieldText(content: Partial<ConceptContent> | undefined, key: keyof ConceptContent): string {
  const value = content?.[key];
  if (value === undefined || value === null) return "";
  if (key === "characters") return (value as ConceptContent["characters"] ?? []).map((c) => `${c.name}: ${c.description}`).join("\n");
  if (key === "brief_alignment") {
    return (value as ConceptContent["brief_alignment"]).map((a) => `${a.brief_field}: ${a.how_addressed}`).join("\n");
  }
  if (Array.isArray(value)) return value.join("\n");
  return String(value);
}

export function changedFields(a: Partial<ConceptContent>, b: Partial<ConceptContent>): (keyof ConceptContent)[] {
  return CONCEPT_FIELDS.filter((f) => fieldText(a, f.key) !== fieldText(b, f.key)).map((f) => f.key);
}

export type DiffPart = { text: string; kind: "same" | "added" | "removed" };

const MAX_TOKENS = 2500;

/** Word-level diff (longest common subsequence over words and whitespace). */
export function wordDiff(a: string, b: string): DiffPart[] {
  if (a === b) return a ? [{ text: a, kind: "same" }] : [];
  const x = a.match(/\s+|[^\s]+/g) ?? [];
  const y = b.match(/\s+|[^\s]+/g) ?? [];
  if (x.length * y.length > MAX_TOKENS * MAX_TOKENS / 4) {
    return [...(a ? [{ text: a, kind: "removed" as const }] : []), ...(b ? [{ text: b, kind: "added" as const }] : [])];
  }
  const n = x.length;
  const m = y.length;
  const table: number[][] = Array.from({ length: n + 1 }, () => new Array<number>(m + 1).fill(0));
  for (let i = n - 1; i >= 0; i--) {
    for (let j = m - 1; j >= 0; j--) {
      table[i][j] = x[i] === y[j] ? table[i + 1][j + 1] + 1 : Math.max(table[i + 1][j], table[i][j + 1]);
    }
  }
  const parts: DiffPart[] = [];
  const push = (text: string, kind: DiffPart["kind"]) => {
    const last = parts[parts.length - 1];
    if (last && last.kind === kind) last.text += text;
    else parts.push({ text, kind });
  };
  let i = 0;
  let j = 0;
  while (i < n && j < m) {
    if (x[i] === y[j]) { push(x[i], "same"); i++; j++; }
    else if (table[i + 1][j] >= table[i][j + 1]) { push(x[i], "removed"); i++; }
    else { push(y[j], "added"); j++; }
  }
  while (i < n) push(x[i++], "removed");
  while (j < m) push(y[j++], "added");
  return parts;
}

export function versionLabel(v: Pick<ConceptVersion, "concept_id" | "version">): string {
  return `${v.concept_id} v${v.version}`;
}

/** Editor form <-> concept content. Lists are edited one item per line; characters and brief fit as "Name: text". */
export type ConceptForm = Record<keyof ConceptContent, string>;

export function toForm(content: ConceptContent): ConceptForm {
  const form = {} as ConceptForm;
  for (const f of CONCEPT_FIELDS) form[f.key] = fieldText(content, f.key);
  return form;
}

function lines(text: string): string[] {
  return text.split("\n").map((l) => l.trim()).filter(Boolean);
}

function pairs(text: string): [string, string][] {
  return lines(text).map((l) => {
    const at = l.indexOf(":");
    return at > 0 ? [l.slice(0, at).trim(), l.slice(at + 1).trim()] : [l, ""];
  });
}

export function fromForm(form: ConceptForm): ConceptContent {
  return {
    title: form.title.trim(),
    logline: form.logline.trim(),
    synopsis: form.synopsis.trim(),
    tone: form.tone.trim(),
    visual_style: form.visual_style.trim(),
    structure: lines(form.structure),
    key_scenes: lines(form.key_scenes),
    characters: pairs(form.characters).map(([name, description]) => ({ name, description })),
    brief_alignment: pairs(form.brief_alignment).map(([brief_field, how_addressed]) => ({ brief_field, how_addressed })),
    risks: lines(form.risks),
  };
}

/** Characters in the list whose name does not appear anywhere in the narrative (first name is enough). */
export function charactersMissingFromNarrative(form: ConceptForm): string[] {
  const narrative = `${form.synopsis}\n${form.logline}\n${form.key_scenes}`.toLowerCase();
  return pairs(form.characters)
    .map(([name]) => name)
    .filter((name) => {
      const first = name.split(/\s+/)[0]?.toLowerCase() ?? "";
      return first.length > 1 && !narrative.includes(first);
    });
}
