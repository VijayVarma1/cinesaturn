"""Bounded, streaming uploads (Phase 8, H-06): never hold a whole upload in memory, stop at the limit."""

import hashlib
from pathlib import Path

CHUNK = 1024 * 1024


class UploadTooLarge(Exception):
    pass


async def save_upload(upload, destination: Path, max_bytes: int) -> tuple[int, str]:
    """Stream an UploadFile to `destination`; returns (bytes, sha256). Deletes the partial file on any error."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    digest, total = hashlib.sha256(), 0
    try:
        with open(destination, "wb") as out:
            while chunk := await upload.read(CHUNK):
                total += len(chunk)
                if total > max_bytes:
                    raise UploadTooLarge(f"The upload is larger than {max_bytes // (1024 * 1024)} MB.")
                digest.update(chunk)
                out.write(chunk)
    except BaseException:
        destination.unlink(missing_ok=True)
        raise
    return total, digest.hexdigest()
