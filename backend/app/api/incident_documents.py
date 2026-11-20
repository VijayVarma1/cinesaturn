
import os
import uuid
import zipfile

from pathlib import Path

from fastapi import APIRouter, File, HTTPException, UploadFile

from app.services.document_ingestion import (
    MAX_FILE_SIZE,
    DocumentIngestionError,
    ingest_document,
)


router = APIRouter(tags=["Incident Documents"])

BASE_DIR = Path(__file__).resolve().parents[2]

DATA_DIR = Path(
    os.environ.get(
        "CINEFORGE_DATA_DIR",
        str(BASE_DIR / "data")
    )
).expanduser()

UPLOAD_DIR = DATA_DIR / "incident_documents"

CHUNK_SIZE = 1024 * 1024


def validate_file_signature(path: Path, extension: str) -> None:
    with path.open("rb") as file:
        signature = file.read(8)

    if extension == ".pdf":
        if not signature.startswith(b"%PDF-"):
            raise HTTPException(
                status_code=400,
                detail="The uploaded file is not a valid PDF."
            )

    elif extension == ".docx":
        if not signature.startswith(b"PK"):
            raise HTTPException(
                status_code=400,
                detail="The uploaded file is not a valid DOCX file."
            )

        try:
            with zipfile.ZipFile(path) as archive:
                names = set(archive.namelist())

                if "word/document.xml" not in names:
                    raise HTTPException(
                        status_code=400,
                        detail="Invalid DOCX document structure."
                    )

                if sum(
                    item.file_size for item in archive.infolist()
                ) > 200 * 1024 * 1024:
                    raise HTTPException(
                        status_code=400,
                        detail="DOCX contents exceed the allowed size."
                    )

        except zipfile.BadZipFile as exc:
            raise HTTPException(
                status_code=400,
                detail="The DOCX archive is damaged or invalid."
            ) from exc


@router.post("/api/incidents/upload")
async def upload_incident_document(
    file: UploadFile = File(...)
):
    original_filename = (
        (file.filename or "incident_document")
        .replace("\\", "/")
        .split("/")[-1]
    )

    extension = Path(original_filename).suffix.lower()

    if extension not in {".pdf", ".docx"}:
        raise HTTPException(
            status_code=400,
            detail="Only PDF and DOCX files are supported."
        )

    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

    document_id = str(uuid.uuid4())
    stored_filename = f"{document_id}{extension}"
    destination = UPLOAD_DIR / stored_filename

    total_size = 0

    try:
        with destination.open("wb") as output:
            while True:
                chunk = await file.read(CHUNK_SIZE)

                if not chunk:
                    break

                total_size += len(chunk)

                if total_size > MAX_FILE_SIZE:
                    raise HTTPException(
                        status_code=413,
                        detail="Maximum upload size is 50 MB."
                    )

                output.write(chunk)

        if total_size == 0:
            raise HTTPException(
                status_code=400,
                detail="The uploaded file is empty."
            )

        validate_file_signature(destination, extension)

        result = ingest_document(destination)

        return {
            "document_id": document_id,
            "original_filename": original_filename,
            "stored_filename": stored_filename,
            "format": result["format"],
            "status": result["status"],
            "storage": "local",
            "extraction": result
        }

    except DocumentIngestionError as exc:
        destination.unlink(missing_ok=True)

        raise HTTPException(
            status_code=422,
            detail=str(exc)
        ) from exc

    except Exception:
        destination.unlink(missing_ok=True)
        raise

    finally:
        await file.close()
