"""
Application logging (Phase 8, H-01).

- Rotating files: DATA_DIR/logs/cineforge.log (5 MB x 5), UTF-8, plus the console.
- Every line carries the request id (X-Request-ID) of the API call that caused it, or "-".
- **Content rule:** logs record identifiers, statuses, timings and error codes only. Briefs, prompts, screenplay text,
  transcripts, incident-report text and model output are never logged (LFI material can be confidential). Error
  messages are logged only for codes whose messages are written by Cinesaturn itself (SAFE_CODES).
"""

import contextvars
import logging
import os
from logging.handlers import RotatingFileHandler

from app.core.config import DATA_DIR

LOG_DIR = DATA_DIR / "logs"
LOG_FILE = LOG_DIR / "cineforge.log"
request_id: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")

# messages for these codes are fixed text from Cinesaturn, never echoes of user or model content
SAFE_CODES = {"provider_unavailable", "provider_timeout", "gpu_unavailable", "model_not_found", "configuration_error",
              "reference_changed", "image_changed", "interrupted", "cancelled", "disk_space"}


class _RequestId(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id.get()
        return True


def configure_logging() -> logging.Logger:
    logger = logging.getLogger("cineforge")
    if getattr(logger, "_cineforge_configured", False):
        return logger
    level = os.environ.get("CINEFORGE_LOG_LEVEL", "INFO").upper()
    logger.setLevel(getattr(logging, level, logging.INFO))
    logger.propagate = False
    fmt = logging.Formatter("%(asctime)s %(levelname)-7s %(name)s [%(request_id)s] %(message)s")
    handlers: list[logging.Handler] = [logging.StreamHandler()]
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        handlers.append(RotatingFileHandler(LOG_FILE, maxBytes=5 * 1024 * 1024, backupCount=5, encoding="utf-8"))
    except OSError:  # a read-only data folder must not stop the studio; the console still works
        pass
    for h in handlers:
        h.setFormatter(fmt)
        h.addFilter(_RequestId())
        logger.addHandler(h)
    logger._cineforge_configured = True
    return logger


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(f"cineforge.{name}")


def safe_error(code: str | None, message: str | None) -> str:
    """What may go into a log line for a failure: the code, and the message only for CineForge-authored codes."""
    if code in SAFE_CODES and message:
        return f"{code}: {message[:200]}"
    return f"{code or 'error'} (details in the job record)"


def logged_jobs(kind: str, model: str):
    """Decorator for background runners taking a job id or a list of ids: logs start and the outcome
    (status counts, durations, failure codes). `model` is "generation" or "render"."""
    import functools
    import time

    def deco(fn):
        @functools.wraps(fn)
        def inner(job_ids, *args, **kwargs):
            ids = [job_ids] if isinstance(job_ids, str) else list(job_ids)
            log = get_logger("jobs")
            log.info("%s start: %d job(s) %s", kind, len(ids), ",".join(i[:8] for i in ids[:20]))
            started = time.perf_counter()
            try:
                return fn(job_ids, *args, **kwargs)
            except Exception:
                log.exception("%s crashed", kind)
                raise
            finally:
                _summarise(log, kind, model, ids, time.perf_counter() - started)
        return inner
    return deco


def _summarise(log: logging.Logger, kind: str, model: str, ids: list[str], seconds: float) -> None:
    try:
        from app.core.database import SessionLocal
        from app.models import GenerationJob
        from app.models.editing import RenderJob

        cls = RenderJob if model == "render" else GenerationJob
        with SessionLocal() as db:
            jobs = [j for j in (db.get(cls, i) for i in ids) if j is not None]
            counts: dict[str, int] = {}
            for j in jobs:
                counts[j.status] = counts.get(j.status, 0) + 1
            log.info("%s done in %.1f s: %s", kind, seconds, ", ".join(f"{k}={v}" for k, v in sorted(counts.items())))
            for j in jobs:
                if j.status == "failed":
                    code = getattr(j, "error_code", None)
                    log.warning("%s job %s failed: %s", kind, j.id[:8],
                                safe_error(code, getattr(j, "error_message", None) or getattr(j, "error", None)))
    except Exception:  # noqa: BLE001 - logging must never break a job runner
        log.debug("could not summarise %s", kind, exc_info=True)
