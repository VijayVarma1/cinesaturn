"""Phase 11.8: search across a project's documents - keyword + meaning, combined, optionally re-ranked.

The "local hybrid search RAG" pattern (awesome-llm-apps), rebuilt inside CineForge's own SQLite database:
  * keyword  - SQLite FTS5 with BM25 ranking (always available),
  * meaning  - embeddings from the local `text_embedding` model (optional; CPU),
  * combined - reciprocal rank fusion, so a passage found both ways rises to the top,
  * re-rank  - optional: the local text model orders the best few passages by relevance.
Every result names its document and page, so an answer can always be checked against the source.
Nothing leaves the machine. Search never changes a document.
"""

import logging
import re

from sqlalchemy import delete, or_, select, text
from sqlalchemy.orm import Session

from app.ai.embeddings import cosine, text_embeddings
from app.core.database import SessionLocal
from app.models import Project, ProjectDocument
from app.models.document import DocumentChunk

_log = logging.getLogger(__name__)
CHUNK_CHARS, OVERLAP_CHARS = 900, 150
RRF_K, RERANK_TOP = 60, 8
EMBED_BATCH = 32
RERANK_SCHEMA = {"type": "object", "properties": {"ranking": {"type": "array", "maxItems": RERANK_TOP, "items": {
    "type": "object", "properties": {"n": {"type": "integer"}, "relevance": {"type": "integer"}},
    "required": ["n", "relevance"]}}}, "required": ["ranking"]}


class SearchError(Exception):
    def __init__(self, message: str, status_code: int = 422):
        super().__init__(message)
        self.message, self.status_code = message, status_code


# ---------------------------------------------------------------- indexing

def chunk_text(page_text: str) -> list[str]:
    """Passages of about CHUNK_CHARS, cut at paragraph or sentence ends, overlapping a little."""
    clean = re.sub(r"[ \t]+", " ", page_text or "").strip()
    if not clean:
        return []
    pieces = [p.strip() for p in re.split(r"(?<=[.!?])\s+|\n{2,}", clean) if p.strip()]
    out, current = [], ""
    for piece in pieces:
        if current and len(current) + len(piece) + 1 > CHUNK_CHARS:
            out.append(current)
            current = current[-OVERLAP_CHARS:].split(" ", 1)[-1] + " " + piece
        else:
            current = f"{current} {piece}".strip()
        while len(current) > CHUNK_CHARS * 1.5:          # one very long sentence
            out.append(current[:CHUNK_CHARS])
            current = current[CHUNK_CHARS - OVERLAP_CHARS:]
    if current:
        out.append(current)
    return out


def _live_documents(db: Session, project_id: int) -> list[ProjectDocument]:
    return list(db.scalars(select(ProjectDocument).where(ProjectDocument.project_id == project_id,
                                                         ProjectDocument.superseded_by.is_(None))))


def index_document(db: Session, doc: ProjectDocument) -> int:
    """(Re)build a document's passages for keyword search. Returns the passage count."""
    from app.lfi.documents import read_pages

    db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == doc.document_id))
    pages = read_pages(doc).get("pages") or []
    n = 0
    for page in pages:
        for piece in chunk_text(page.get("text") or ""):
            db.add(DocumentChunk(project_id=doc.project_id, document_id=doc.document_id,
                                 page=page.get("page_number"), chunk=n, text=piece))
            n += 1
    db.commit()
    return n


def ensure_indexed(db: Session, project: Project) -> None:
    indexed = set(db.scalars(select(DocumentChunk.document_id).where(DocumentChunk.project_id == project.id)
                             .distinct()))
    for doc in _live_documents(db, project.id):
        if doc.document_id not in indexed:
            index_document(db, doc)


def embed_missing(project_id: int, session_factory=SessionLocal) -> int:
    """Add embeddings to passages that have none (background, after an upload or on first search)."""
    done = 0
    with session_factory() as db:
        while True:
            rows = list(db.scalars(select(DocumentChunk).where(DocumentChunk.project_id == project_id,
                                                               DocumentChunk.embedding.is_(None))
                                   .order_by(DocumentChunk.id).limit(EMBED_BATCH)))
            if not rows:
                return done
            result = text_embeddings([r.text for r in rows], "document")
            if result is None:          # no embedding model configured or pulled: keyword search only
                return done
            vectors, model_id = result
            for row, vector in zip(rows, vectors):
                row.embedding, row.embed_model = vector, model_id
            db.commit()
            done += len(rows)


# ---------------------------------------------------------------- searching

# Words that carry no meaning for keyword matching. Without this, "injury to the arm" matched every passage on
# "to" and "the" (found in 0.19.0 production validation).
STOPWORDS = frozenset(
    "a an and are as at be been but by for from has have he her his i if in into is it its of on or our she so "
    "than that the their them then there these they this to was we were what when where which who why will with "
    "you your".split())


def _words(query: str) -> list[str]:
    words = re.findall(r"\w+", query.lower())
    kept = [w for w in words if w not in STOPWORDS]
    return kept or words                     # a query of only stopwords still searches for them


def _fts_query(query: str) -> str:
    return " OR ".join(f'"{w}"' for w in _words(query)[:24])


def keyword(db: Session, project_id: int, query: str, limit: int) -> list[int]:
    match = _fts_query(query)
    if not match:
        return []
    if db.get_bind().dialect.name == "sqlite":
        rows = db.execute(text("SELECT c.id FROM document_chunks_fts f JOIN document_chunks c ON c.id = f.rowid "
                               "WHERE document_chunks_fts MATCH :m AND c.project_id = :p ORDER BY bm25(document_chunks_fts) "
                               "LIMIT :n"), {"m": match, "p": project_id, "n": limit})
        return [r[0] for r in rows]
    words = _words(query)[:8]                               # other databases: plain substring match
    rows = db.scalars(select(DocumentChunk.id).where(DocumentChunk.project_id == project_id,
                                                     or_(*[DocumentChunk.text.ilike(f"%{w}%") for w in words]))
                      .limit(limit))
    return list(rows)


def meaning(db: Session, project_id: int, query: str, limit: int) -> list[int] | None:
    rows = db.execute(select(DocumentChunk.id, DocumentChunk.embedding)
                      .where(DocumentChunk.project_id == project_id, DocumentChunk.embedding.is_not(None))).all()
    if not rows:
        return None
    result = text_embeddings([query], "query")
    if result is None:
        return None
    q = result[0][0]
    scored = sorted(((cosine(q, vec), cid) for cid, vec in rows if vec), reverse=True)
    return [cid for _, cid in scored[:limit]]


def fuse(*rankings: list[int] | None) -> dict[int, float]:
    scores: dict[int, float] = {}
    for ranking in rankings:
        for rank, cid in enumerate(ranking or []):
            scores[cid] = scores.get(cid, 0.0) + 1.0 / (RRF_K + rank + 1)
    return scores


def rerank(db: Session, project: Project, query: str, rows: list[dict]) -> list[dict] | None:
    """The local text model orders the best passages by relevance (0-3). None if it could not run."""
    from app.ai.jobs import create_text_job, run_job
    from app.models import GenerationJob

    top = rows[:RERANK_TOP]
    prompt = (f"Question: {query}\n\nPassages:\n" + "\n".join(f"[{n}] {r['text'][:600]}" for n, r in enumerate(top, 1))
              + "\n\nFor every passage give relevance 0 (unrelated) to 3 (answers the question directly). "
                "Judge only what the passage says.")
    try:
        job = create_text_job(db, task="search_rerank", prompt=prompt, json_schema=RERANK_SCHEMA,
                              system="You rank document passages for a search. Return only JSON matching the schema.",
                              project_id=project.id, metadata={"kind": "search_rerank"})
        run_job(job.id)
        db.expire_all()
        done = db.get(GenerationJob, job.id)
    except Exception as exc:
        _log.info("Re-ranking unavailable: %s", exc)
        return None
    if done is None or done.status != "succeeded" or not done.result_json:
        return None
    relevance = {int(x["n"]): int(x["relevance"]) for x in done.result_json.get("ranking") or [] if "n" in x}
    for n, r in enumerate(top, 1):
        r["relevance"] = relevance.get(n, 0)
    return sorted(top, key=lambda r: -r["relevance"]) + rows[RERANK_TOP:]


def search(db: Session, project: Project, query: str, limit: int = 10, use_rerank: bool = False) -> dict:
    query = (query or "").strip()
    if len(query) < 2:
        raise SearchError("Type at least two characters to search.")
    ensure_indexed(db, project)
    if db.scalar(select(DocumentChunk.id).where(DocumentChunk.project_id == project.id,
                                                DocumentChunk.embedding.is_(None)).limit(1)) is not None:
        embed_missing(project.id)        # older uploads: embeddings are added on first search when a model exists
        db.expire_all()
    pool = max(limit * 3, 20)
    by_word, by_meaning = keyword(db, project.id, query, pool), meaning(db, project.id, query, pool)
    scores = fuse(by_word, by_meaning)
    ids = sorted(scores, key=lambda c: -scores[c])[:max(limit, RERANK_TOP)]
    chunks = {c.id: c for c in db.scalars(select(DocumentChunk).where(DocumentChunk.id.in_(ids)))}
    names = {d.document_id: d.original_filename for d in _live_documents(db, project.id)}
    rows = []
    for cid in ids:
        c = chunks.get(cid)
        if c is None or c.document_id not in names:
            continue
        rows.append({"chunk_id": c.id, "document_id": c.document_id, "filename": names[c.document_id],
                     "page": c.page, "text": c.text, "score": round(scores[cid], 5),
                     "matched_by": [m for m, r in (("keyword", by_word), ("meaning", by_meaning)) if r and cid in r]})
    notes, reranked = [], False
    if by_meaning is None:
        notes.append("Meaning-based search is off (no local embedding model: 'ollama pull nomic-embed-text'). "
                     "Results match your words only.")
    if use_rerank and rows:
        ordered = rerank(db, project, query, rows)
        if ordered is None:
            notes.append("Re-ranking could not run (local text model unavailable); results are in search order.")
        else:
            rows, reranked = ordered, True
    return {"query": query, "mode": "hybrid" if by_meaning is not None else "keyword", "reranked": reranked,
            "results": rows[:limit], "notes": notes}
