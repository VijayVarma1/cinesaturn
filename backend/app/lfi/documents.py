"""
LFI document register: page-level text, SHA-256 fingerprint, version chain and OCR status for every
investigation document. Originals are never modified; text is re-derived from the stored original on demand.
"""

import hashlib
import re
from pathlib import Path

from docx import Document
from pypdf import PdfReader
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Project, ProjectDocument
from app.core.logging import get_logger

_log = get_logger("lfi.documents")

MIN_PAGE_CHARS = 25   # a page with less text than this is treated as needing OCR, never as "extracted"
LFI_ROLES = ("incident_investigation_report", "source_document", "reference")


def stored_path(doc: ProjectDocument) -> Path:
    from app.api.project_documents import UPLOAD_DIR

    return UPLOAD_DIR / doc.stored_filename


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _docx_pages(path: Path) -> tuple[list[dict], str]:
    """DOCX has no fixed pages. Split at explicit page breaks (and Word's rendered page breaks when present);
    otherwise everything is page 1 and paragraphs are located by number."""
    document = Document(str(path))
    body = document.element.body
    pages: list[list[str]] = [[]]
    breaks = 0
    paragraph_no = 0
    for child in body.iterchildren():
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            xml = child.xml
            text = "".join(t.text or "" for t in child.iter() if t.tag.endswith("}t")).strip()
            hard = 'w:type="page"' in xml or "lastRenderedPageBreak" in xml or "pageBreakBefore" in xml
            if hard and pages[-1]:
                pages.append([])
                breaks += 1
            if text:
                paragraph_no += 1
                pages[-1].append(text)
        elif tag == "tbl":
            for row in child.iter():
                if row.tag.endswith("}tr"):
                    cells = []
                    for cell in row.iter():
                        if cell.tag.endswith("}tc"):
                            cells.append(" ".join((t.text or "") for t in cell.iter() if t.tag.endswith("}t")).strip())
                    if any(cells):
                        pages[-1].append(" | ".join(cells))
    result = [{"page_number": i, "text": "\n".join(lines)} for i, lines in enumerate(pages, 1) if lines or i == 1]
    return result, ("docx_page_breaks" if breaks else "docx_single_section")


def read_pages(doc: ProjectDocument) -> dict:
    """Return {'pages', 'page_basis', 'ocr_pages', 'status', 'errors'} from the stored original."""
    path = stored_path(doc)
    errors: list[str] = []
    if not path.exists():
        return {"pages": [], "page_basis": "missing", "ocr_pages": [], "status": "missing",
                "errors": ["The stored original document is missing."]}
    if doc.format == "pdf":
        try:
            reader = PdfReader(str(path))
            pages = [{"page_number": i, "text": (p.extract_text() or "").strip()} for i, p in enumerate(reader.pages, 1)]
        except Exception as exc:  # pypdf raises many types for damaged files
            _log.warning("PDF could not be read (%s)", type(exc).__name__)
            return {"pages": [], "page_basis": "pdf", "ocr_pages": [], "status": "error", "errors": [str(exc)[:300]]}
        basis = "pdf"
    else:
        try:
            pages, basis = _docx_pages(path)
        except Exception as exc:
            _log.warning("DOCX could not be read (%s)", type(exc).__name__)
            return {"pages": [], "page_basis": "docx", "ocr_pages": [], "status": "error", "errors": [str(exc)[:300]]}
    ocr = [p["page_number"] for p in pages if len(re.sub(r"\s+", "", p["text"])) < MIN_PAGE_CHARS]
    if pages and len(ocr) == len(pages):
        status = "ocr_required"
    elif ocr:
        status = "partial_ocr_required"
        errors.append(f"Page(s) {', '.join(map(str, ocr))} contain no extractable text (scanned?). "
                      "They were NOT treated as extracted; OCR is required to use them as evidence.")
    else:
        status = "extracted"
    return {"pages": pages, "page_basis": basis, "ocr_pages": ocr, "status": status, "errors": errors}


def register(db: Session, doc: ProjectDocument) -> ProjectDocument:
    """Fingerprint + page extraction + version chain. Called after upload and on demand for older uploads."""
    path = stored_path(doc)
    if path.exists():
        doc.sha256 = sha256_file(path)
    info = read_pages(doc)
    doc.extraction = {"page_basis": info["page_basis"], "ocr_pages": info["ocr_pages"], "status": info["status"],
                      "errors": info["errors"], "page_count": len(info["pages"]),
                      "chars": sum(len(p["text"]) for p in info["pages"])}
    if info["status"] in ("ocr_required", "partial_ocr_required", "error", "missing"):
        doc.message = (info["errors"][0] if info["errors"] else "No extractable text: OCR required.")[:1000]
    if doc.doc_version in (None, 1):
        earlier = db.scalars(select(ProjectDocument).where(
            ProjectDocument.project_id == doc.project_id, ProjectDocument.original_filename == doc.original_filename,
            ProjectDocument.id != doc.id, ProjectDocument.superseded_by.is_(None))).all()
        for old in earlier:
            if old.sha256 == doc.sha256:
                continue
            old.superseded_by = doc.document_id
            doc.doc_version = max(doc.doc_version or 1, (old.doc_version or 1) + 1)
    db.commit()
    db.refresh(doc)
    return doc


def lfi_documents(db: Session, project: Project, include_superseded: bool = True) -> list[ProjectDocument]:
    q = select(ProjectDocument).where(ProjectDocument.project_id == project.id).order_by(ProjectDocument.uploaded_at)
    docs = [d for d in db.scalars(q) if d.role in LFI_ROLES]
    for d in docs:
        if d.sha256 is None or d.extraction is None:
            register(db, d)
    return docs if include_superseded else [d for d in docs if d.superseded_by is None]


def page_text(db: Session, project: Project, document_id: str, page: int) -> dict:
    doc = db.scalars(select(ProjectDocument).where(ProjectDocument.project_id == project.id,
                                                   ProjectDocument.document_id == document_id)).first()
    if doc is None:
        return {}
    info = read_pages(doc)
    match = next((p for p in info["pages"] if p["page_number"] == page), None)
    return {"document_id": document_id, "filename": doc.original_filename, "page": page,
            "page_count": len(info["pages"]), "page_basis": info["page_basis"],
            "ocr_required": page in info["ocr_pages"], "text": match["text"] if match else ""}


def serialize(doc: ProjectDocument) -> dict:
    return {"document_id": doc.document_id, "filename": doc.original_filename, "role": doc.role, "format": doc.format,
            "sha256": doc.sha256, "version": doc.doc_version, "superseded_by": doc.superseded_by,
            "status": (doc.extraction or {}).get("status", doc.status), "page_count": (doc.extraction or {}).get("page_count"),
            "page_basis": (doc.extraction or {}).get("page_basis"), "ocr_pages": (doc.extraction or {}).get("ocr_pages", []),
            "errors": (doc.extraction or {}).get("errors", []), "uploaded_at": doc.uploaded_at, "size_bytes": doc.size_bytes}
