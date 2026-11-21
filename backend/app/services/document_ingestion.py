
from pathlib import Path

from docx import Document
from pypdf import PdfReader
from app.core.logging import get_logger

_log = get_logger("services.document_ingestion")


MAX_FILE_SIZE = 50 * 1024 * 1024  # 50 MB

SUPPORTED_EXTENSIONS = {".pdf", ".docx"}


class DocumentIngestionError(Exception):
    """Raised when an incident document cannot be processed."""


def validate_document(file_path: str | Path) -> Path:
    path = Path(file_path)

    if not path.exists() or not path.is_file():
        raise DocumentIngestionError("Document file was not found.")

    if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
        raise DocumentIngestionError(
            "Unsupported format. Only PDF and DOCX are supported."
        )

    if path.stat().st_size == 0:
        raise DocumentIngestionError("The uploaded document is empty.")

    if path.stat().st_size > MAX_FILE_SIZE:
        raise DocumentIngestionError(
            "Document exceeds the maximum allowed size of 50 MB."
        )

    return path


def extract_pdf(path: Path) -> dict:
    try:
        reader = PdfReader(str(path), strict=True)

        if reader.is_encrypted:
            raise DocumentIngestionError(
                "Password-protected PDFs are not supported yet."
            )

        pages = []

        for page_number, page in enumerate(reader.pages, start=1):
            text = page.extract_text() or ""

            pages.append({
                "page_number": page_number,
                "text": text.strip()
            })

        full_text = "\n\n".join(
            page["text"] for page in pages if page["text"]
        )

        if not full_text.strip():
            return {
                "filename": path.name,
                "format": "pdf",
                "status": "ocr_required",
                "message": (
                    "No extractable text found. "
                    "This may be a scanned PDF requiring OCR."
                ),
                "page_count": len(pages),
                "pages": pages,
                "text": ""
            }

        return {
            "filename": path.name,
            "format": "pdf",
            "status": "extracted",
            "page_count": len(pages),
            "pages": pages,
            "text": full_text
        }

    except DocumentIngestionError:
        raise
    except Exception as exc:
        _log.warning("PDF extraction failed (%s)", type(exc).__name__)
        raise DocumentIngestionError(
            f"Could not read PDF: {exc}"
        ) from exc


def extract_docx(path: Path) -> dict:
    try:
        document = Document(str(path))

        paragraphs = [
            paragraph.text.strip()
            for paragraph in document.paragraphs
            if paragraph.text.strip()
        ]

        tables = []

        for table_number, table in enumerate(document.tables, start=1):
            rows = []

            for row in table.rows:
                rows.append([
                    cell.text.strip() for cell in row.cells
                ])

            tables.append({
                "table_number": table_number,
                "rows": rows
            })

        sections = []

        if paragraphs:
            sections.append("\n".join(paragraphs))

        for table in tables:
            sections.append(
                "\n".join(
                    " | ".join(row) for row in table["rows"]
                )
            )

        full_text = "\n\n".join(sections)

        if not full_text.strip():
            raise DocumentIngestionError(
                "No extractable text found in the DOCX document."
            )

        return {
            "filename": path.name,
            "format": "docx",
            "status": "extracted",
            "paragraph_count": len(paragraphs),
            "table_count": len(tables),
            "paragraphs": paragraphs,
            "tables": tables,
            "text": full_text
        }

    except DocumentIngestionError:
        raise
    except Exception as exc:
        _log.warning("DOCX extraction failed (%s)", type(exc).__name__)
        raise DocumentIngestionError(
            f"Could not read DOCX: {exc}"
        ) from exc


def ingest_document(file_path: str | Path) -> dict:
    path = validate_document(file_path)

    if path.suffix.lower() == ".pdf":
        return extract_pdf(path)

    if path.suffix.lower() == ".docx":
        return extract_docx(path)

    raise DocumentIngestionError("Unsupported document format.")
