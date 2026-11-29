import { useState } from "react";
import { LoaderCircle, Search } from "lucide-react";

import { api } from "../api/client";
import type { DocumentSearchView } from "../types";

// Phase 11.8: search across this project's documents (keyword + meaning). Every result names its document and page.
export default function DocumentSearch({ projectId }: { projectId: number }) {
  const [query, setQuery] = useState("");
  const [rerank, setRerank] = useState(false);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<DocumentSearchView | null>(null);
  const [error, setError] = useState("");

  async function run(e: React.FormEvent) {
    e.preventDefault();
    if (query.trim().length < 2) return;
    setBusy(true);
    setError("");
    try {
      setResult(await api.searchDocuments(projectId, query.trim(), rerank));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Search failed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="cf-doc-search">
      <form onSubmit={run} className="cf-doc-search-form" role="search">
        <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search these documents…"
          aria-label="Search documents" maxLength={300} />
        <label title="The local text model orders the best passages (slower; uses the GPU)">
          <input type="checkbox" checked={rerank} onChange={(e) => setRerank(e.target.checked)} /> Re-rank
        </label>
        <button className="cf-stage-btn" disabled={busy || query.trim().length < 2}>
          {busy ? <LoaderCircle className="cf-spinner" size={12} /> : <Search size={12} />} Search
        </button>
      </form>
      {error && <div className="cf-stage-error">{error}</div>}
      {result && (
        <>
          <small className="cf-muted">
            {result.results.length} passage(s) · {result.mode === "hybrid" ? "keyword + meaning" : "keyword only"}
            {result.reranked ? " · re-ranked" : ""}
          </small>
          {result.notes.map((n) => <small key={n} className="cf-muted">{n}</small>)}
          <ol className="cf-doc-results">
            {result.results.map((r) => (
              <li key={r.chunk_id}>
                <strong>{r.filename}{r.page ? `, page ${r.page}` : ""}</strong>
                <small className="cf-muted"> · {r.matched_by.join(" + ")}{r.relevance != null ? ` · relevance ${r.relevance}/3` : ""}</small>
                <p>{r.text.length > 420 ? `${r.text.slice(0, 420)}…` : r.text}</p>
              </li>
            ))}
          </ol>
        </>
      )}
    </div>
  );
}
