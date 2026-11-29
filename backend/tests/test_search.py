"""Phase 11.8: search across a project's documents (keyword via FTS5, meaning via local embeddings, fused)."""

import re

import pytest

from tests.helpers import docx_bytes


@pytest.fixture(autouse=True)
def no_local_models(monkeypatch):
    """These tests never reach the workstation's Ollama: with nomic-embed-text installed, the Windows run found
    hybrid results and a real re-ranking job on the GPU (0.19.0 validation). Tests that need embeddings fake them."""
    from app.search import service
    monkeypatch.setattr(service, "text_embeddings", lambda texts, purpose="document": None)

REPORT = ("Incident Investigation Report\n"
          "Sequence of Events\n"
          "At 08:00 the maintenance crew isolated pump P-101 and applied the lockout tag.\n"
          "At 09:15 a technician opened the flange while the line was still under pressure.\n"
          "Hot condensate sprayed onto his forearm; he was treated for a scald injury.\n"
          "Root cause: the permit to work did not require a pressure check before breaking containment.\n")


def upload(client, pid, text=REPORT, name="report.docx"):
    r = client.post(f"/api/projects/{pid}/documents", data={"role": "source_document"},
                    files={"file": (name, docx_bytes(text),
                                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document")})
    assert r.status_code == 201, r.text
    return r.json()


def test_passages_are_cut_at_sentences_and_overlap():
    from app.search.service import CHUNK_CHARS, chunk_text
    text = " ".join(f"Sentence number {i} says something about the pump and the valve." for i in range(60))
    pieces = chunk_text(text)
    assert len(pieces) > 2 and all(len(p) <= CHUNK_CHARS * 1.5 for p in pieces)
    assert all(p.rstrip().endswith(".") for p in pieces[:-1])
    assert chunk_text("   ") == []


def test_keyword_search_names_document_and_page(client, make_project):
    pid = make_project("Search")["id"]
    upload(client, pid)
    upload(client, pid, "Lighthouse logbook\nThe beam failed during the storm.", "logbook.docx")
    r = client.get(f"/api/projects/{pid}/search", params={"q": "pressure flange"}).json()
    assert r["mode"] == "keyword" and r["results"], r
    top = r["results"][0]
    assert top["filename"] == "report.docx" and top["page"] == 1 and "keyword" in top["matched_by"]
    assert "flange" in top["text"]
    assert any("Meaning-based search is off" in n for n in r["notes"])
    other = client.get(f"/api/projects/{pid}/search", params={"q": "beam storm"}).json()["results"]
    assert other[0]["filename"] == "logbook.docx"
    assert client.get(f"/api/projects/{pid}/search", params={"q": "x"}).status_code == 422
    # another project's documents are never searched
    pid2 = make_project("Other")["id"]
    assert client.get(f"/api/projects/{pid2}/search", params={"q": "flange"}).json()["results"] == []


def test_meaning_search_finds_what_the_words_miss(client, make_project, monkeypatch):
    from app.search import service

    concepts = {"burn": ["scald", "burn", "hot", "injury"], "valve": ["flange", "valve", "pump"]}

    def fake(texts, purpose="document"):  # a toy embedding: one dimension per concept
        vecs = [[float(sum(w in t.lower() for w in words)) + 0.01 for words in concepts.values()] for t in texts]
        return vecs, "fake-embed"
    monkeypatch.setattr(service, "text_embeddings", fake)
    pid = make_project("Meaning")["id"]
    upload(client, pid)
    r = client.get(f"/api/projects/{pid}/search", params={"q": "burn"}).json()   # 'burn' is not in the report
    assert r["mode"] == "hybrid" and r["results"]
    assert "scald" in r["results"][0]["text"] and r["results"][0]["matched_by"] == ["meaning"]


def test_older_documents_are_indexed_on_first_search_and_rerank_degrades(client, make_project, monkeypatch):
    from app.ai import jobs
    from app.ai.base import ProviderUnavailableError
    from app.core.database import SessionLocal

    def unavailable(*args, **kwargs):
        raise ProviderUnavailableError("Ollama is not running.", retryable=True)
    monkeypatch.setattr(jobs, "create_text_job", unavailable)         # the local text model cannot run
    from app.models.document import DocumentChunk
    from sqlalchemy import delete

    pid = make_project("Older")["id"]
    doc = upload(client, pid)
    with SessionLocal() as db:                        # as if uploaded before Phase 11.8
        db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == doc["document_id"]))
        db.commit()
    r = client.get(f"/api/projects/{pid}/search", params={"q": "permit to work", "rerank": "true"}).json()
    assert r["results"] and re.search("permit", r["results"][0]["text"], re.I)
    assert r["reranked"] is False and any("Re-ranking could not run" in n for n in r["notes"])


def test_nomic_task_prefixes_are_added(monkeypatch):
    """nomic-embed-text matches poorly without its task prefixes (found in 0.19.0 production validation)."""
    from app.ai import embeddings, registry

    seen = []

    class Provider:
        def embed(self, model_name, texts, options=None):
            seen.append(texts)
            return [[1.0, 0.0] for _ in texts]
    monkeypatch.setattr(registry, "get_provider", lambda _id: Provider())
    assert embeddings.text_embeddings(["a passage"], "document")[1] == "nomic-embed-text"
    embeddings.text_embeddings(["a question"], "query")
    assert seen == [["search_document: a passage"], ["search_query: a question"]]


def test_stopwords_do_not_match_every_passage(client, make_project):
    pid = make_project("Stopwords")["id"]
    upload(client, pid)
    upload(client, pid, "Lighthouse logbook\nThe beam failed during the storm.", "logbook.docx")
    hits = client.get(f"/api/projects/{pid}/search", params={"q": "the beam"}).json()["results"]
    assert [h["filename"] for h in hits] == ["logbook.docx"]        # "the" alone does not pull in the report
    from app.search.service import _fts_query
    assert _fts_query("to the") == '"to" OR "the"'                 # only stopwords: still searched
