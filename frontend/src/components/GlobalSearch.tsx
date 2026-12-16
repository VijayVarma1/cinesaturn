import { useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { LoaderCircle, Search, X } from "lucide-react";

import { api, type SearchResponse, type SearchResult, type WorkspaceTarget } from "../api/client";

/** Global search (top bar): projects, workflows, scenes, characters and locations, assets, documents and designs,
 *  read from the local database. Arrow keys move, Enter opens, Escape closes. */
export default function GlobalSearch({ onClose, onOpen }: {
  onClose: () => void;
  onOpen: (target: WorkspaceTarget) => void;
}) {
  const [query, setQuery] = useState("");
  const [data, setData] = useState<SearchResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [active, setActive] = useState(0);
  const [retry, setRetry] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);
  const q = query.trim();

  useEffect(() => { inputRef.current?.focus(); }, []);

  // Debounced request; state is set only from the timer and the request callbacks.
  useEffect(() => {
    if (q.length < 2) return;
    const ctrl = new AbortController();
    const t = window.setTimeout(() => {
      setLoading(true);
      api.globalSearch(q, ctrl.signal)
        .then((r) => { setData(r); setError(null); setActive(0); })
        .catch((e) => { if (!ctrl.signal.aborted) setError(e instanceof Error ? e.message : String(e)); })
        .finally(() => { if (!ctrl.signal.aborted) setLoading(false); });
    }, 220);
    return () => { ctrl.abort(); window.clearTimeout(t); };
  }, [q, retry]);

  const current = q.length >= 2 && data?.query === q ? data : null;   // never show results for an older query
  const flat = useMemo<SearchResult[]>(() => current?.groups.flatMap((g) => g.results) ?? [], [current]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); onClose(); }
    };
    window.addEventListener("keydown", onKey, true);
    return () => window.removeEventListener("keydown", onKey, true);
  }, [onClose]);

  const open = (r: SearchResult) => { onOpen(r.target); onClose(); };
  const onInputKey = (e: React.KeyboardEvent) => {
    if (!flat.length) return;
    if (e.key === "ArrowDown") { e.preventDefault(); setActive((i) => (i + 1) % flat.length); }
    else if (e.key === "ArrowUp") { e.preventDefault(); setActive((i) => (i - 1 + flat.length) % flat.length); }
    else if (e.key === "Enter") { e.preventDefault(); open(flat[active]); }
  };

  let index = -1;
  return createPortal(
    <div className="cf-search-backdrop" onMouseDown={onClose}>
      <div className="cf-search" role="dialog" aria-modal="true" aria-label="Search Cinesaturn"
        onMouseDown={(e) => e.stopPropagation()} data-testid="global-search">
        <div className="cf-search-bar">
          <Search size={18} aria-hidden="true" />
          <input ref={inputRef} value={query} onChange={(e) => setQuery(e.target.value)} onKeyDown={onInputKey}
            placeholder="Search projects, scenes, characters, assets, documents…" aria-label="Search"
            role="combobox" aria-expanded={flat.length > 0} aria-controls="cf-search-results"
            aria-activedescendant={flat[active] ? `cf-sr-${flat[active].id}` : undefined} />
          {loading && q.length >= 2 && <LoaderCircle className="cf-spinner" size={16} aria-label="Searching" />}
          <button className="icon-button" aria-label="Close search" title="Close (Esc)" onClick={onClose}><X size={16} /></button>
        </div>
        <div className="cf-search-body" id="cf-search-results" role="listbox" aria-label="Search results">
          {q.length < 2 ? (
            <p className="cf-search-hint">Type at least two characters. Searches this computer's studio only.</p>
          ) : error && !current ? (
            <div className="cf-search-hint" role="alert">
              Search failed: {error} <button className="text-button" onClick={() => setRetry((n) => n + 1)}>Try again</button>
            </div>
          ) : current && current.total === 0 ? (
            <p className="cf-search-hint" data-testid="search-empty">No results for “{q}”.</p>
          ) : (
            current?.groups.map((g) => (
              <section key={g.key} className="cf-search-group" aria-label={g.label}>
                <h3>{g.label}</h3>
                {g.results.map((r) => {
                  index += 1;
                  const i = index;
                  return (
                    <button key={r.id} id={`cf-sr-${r.id}`} role="option" aria-selected={i === active}
                      className={`cf-search-result ${i === active ? "active" : ""}`}
                      onMouseEnter={() => setActive(i)} onClick={() => open(r)}>
                      <strong>{r.title}</strong>
                      <small>{r.description}</small>
                    </button>
                  );
                })}
              </section>
            ))
          )}
        </div>
      </div>
    </div>,
    document.body,
  );
}
