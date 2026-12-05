"""Import jobs: store uploaded pages, process them in a background worker, build recipe drafts."""

import logging
import shutil
import threading
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import SessionLocal
from app.images import UnsupportedFile, detect_kind, encode_jpeg, load_image, render_pdf
from app.importer.merge import merge_pages, to_draft
from app.importer.provider import ProviderError, get_provider
from app.importer.schema import PageResult
from app.models import ImportItem, ImportJob, ImportPage, User

log = logging.getLogger(__name__)

_wakeup = threading.Event()


@dataclass
class UploadedFile:
    name: str
    data: bytes


class ImportError_(ValueError):  # noqa: N801 - avoid shadowing builtin ImportError
    pass


def job_dir(job_id: uuid.UUID):
    return get_settings().upload_dir / str(job_id)


def page_path(job_id: uuid.UUID, page_no: int):
    return job_dir(job_id) / f"page-{page_no:04d}.jpg"


def pages_used_last_24h(db: Session, user: User) -> int:
    since = datetime.now(UTC) - timedelta(hours=24)
    return (
        db.scalar(
            select(func.coalesce(func.sum(ImportJob.pages_total), 0)).where(
                ImportJob.user_id == user.id, ImportJob.created_at >= since
            )
        )
        or 0
    )


def create_job(db: Session, user: User, files: list[UploadedFile]) -> ImportJob:
    """Validate and preprocess all files synchronously, then queue the job."""
    settings = get_settings()
    if not files:
        raise ImportError_("no_files")
    if len(files) > settings.import_max_files:
        raise ImportError_("too_many_files")
    total_bytes = sum(len(f.data) for f in files)
    if total_bytes > settings.import_max_upload_mb * 1024 * 1024:
        raise ImportError_("payload_too_large")

    # Preprocess: every page becomes a re-encoded JPEG (metadata stripped).
    pages: list[tuple[str, bytes, str]] = []  # (source_name, jpeg, text_hint)
    for f in files:
        try:
            kind = detect_kind(f.data)
            if kind == "pdf":
                remaining = settings.import_max_pages - len(pages)
                for rp in render_pdf(f.data, settings.import_image_max_edge, max(remaining, 0)):
                    pages.append((f.name, encode_jpeg(rp.image), rp.text))
            else:
                img = load_image(f.data, settings.import_image_max_edge)
                pages.append((f.name, encode_jpeg(img), ""))
        except UnsupportedFile as e:
            raise ImportError_(str(e)) from None
        if len(pages) > settings.import_max_pages:
            raise ImportError_("too_many_pages")
    if not pages:
        raise ImportError_("no_pages")

    if settings.ai_daily_page_limit and pages_used_last_24h(db, user) + len(pages) > settings.ai_daily_page_limit:
        raise ImportError_("daily_limit_reached")

    job = ImportJob(
        user_id=user.id,
        status="queued",
        source_names=[f.name for f in files],
        pages_total=len(pages),
        pages_done=0,
    )
    db.add(job)
    db.flush()
    d = job_dir(job.id)
    d.mkdir(parents=True, exist_ok=True)
    for i, (name, jpeg, hint) in enumerate(pages, start=1):
        page_path(job.id, i).write_bytes(jpeg)
        job.pages.append(ImportPage(page_no=i, source_name=name, text_hint=hint, status="pending"))
    db.commit()
    _wakeup.set()
    return job


def claim_next_job(db: Session) -> uuid.UUID | None:
    row = db.execute(
        text(
            "UPDATE import_jobs SET status='running' WHERE id = ("
            "  SELECT id FROM import_jobs WHERE status='queued' ORDER BY created_at "
            "  FOR UPDATE SKIP LOCKED LIMIT 1"
            ") RETURNING id"
        )
    ).first()
    db.commit()
    return row[0] if row else None


def process_job(job_id: uuid.UUID) -> None:
    """Process all pending pages of a job, then (re)build the drafts."""
    provider = get_provider()
    with SessionLocal() as db:
        job = db.get(ImportJob, job_id)
        if job is None:
            return
        job.status = "running"
        db.commit()

        previous: dict | None = None
        for page in sorted(job.pages, key=lambda p: p.page_no):
            if page.status == "done":
                recs = (page.result or {}).get("recipes") or []
                previous = recs[-1] if recs else None
                continue
            try:
                jpeg = page_path(job.id, page.page_no).read_bytes()
                result = provider.extract_page(
                    jpeg,
                    page_no=page.page_no,
                    pages_total=job.pages_total,
                    previous=previous,
                    text_hint=page.text_hint,
                )
                page.result = result.model_dump()
                page.status = "done"
                page.error = None
                previous = page.result["recipes"][-1] if result.recipes else None
            except ProviderError as e:
                page.status, page.error = "failed", str(e)
                previous = None
            except FileNotFoundError:
                page.status, page.error = "failed", "page_file_missing"
                previous = None
            except Exception:  # never let one page kill the job
                log.exception("Unexpected error on page %s of job %s", page.page_no, job.id)
                page.status, page.error = "failed", "internal_error"
                previous = None
            job.pages_done = sum(1 for p in job.pages if p.status in ("done", "failed"))
            db.commit()

        rebuild_items(db, job)
        failed = [p for p in job.pages if p.status == "failed"]
        if failed and len(failed) == len(job.pages):
            job.status = "failed"
            job.error = failed[0].error
        else:
            job.status = "done"
            job.error = None
        job.finished_at = datetime.now(UTC)
        db.commit()


def rebuild_items(db: Session, job: ImportJob) -> None:
    """Merge page results into drafts; keep drafts the user already edited, saved or discarded."""
    page_results = [
        (p.page_no, PageResult.model_validate(p.result) if p.status == "done" and p.result else None) for p in job.pages
    ]
    merged = merge_pages(page_results)

    def keyed(entries, pages_of):
        """Key = (source pages, ordinal among entries with the same pages): stable across rebuilds."""
        counts: dict[tuple, int] = {}
        out = []
        for e in entries:
            pages = tuple(pages_of(e))
            n = counts.get(pages, 0)
            counts[pages] = n + 1
            out.append(((pages, n), e))
        return out

    existing = dict(keyed(sorted(job.items, key=lambda i: i.position), lambda i: i.source_pages))
    keep_keys = {k for k, i in existing.items() if i.edited or i.status != "pending"}

    new_items: list[tuple[tuple, ImportItem]] = [(k, existing[k]) for k in keep_keys]
    merged_order: dict[tuple, int] = {}
    for idx, (key, m) in enumerate(keyed(merged, lambda m: m.source_pages)):
        merged_order[key] = idx
        if key in keep_keys:
            continue
        item = existing.get(key)
        if item is None:
            item = ImportItem(job_id=job.id, position=0, source_pages=m.source_pages, recipe=to_draft(m.recipe))
        else:
            item.recipe = to_draft(m.recipe)
        new_items.append((key, item))

    new_items.sort(
        key=lambda ki: (
            min(ki[1].source_pages) if ki[1].source_pages else 0,
            merged_order.get(ki[0], 10_000 + ki[1].position),
        )
    )
    new_items = [i for _, i in new_items]
    for pos, item in enumerate(new_items):
        item.position = pos
    job.items = new_items
    db.flush()


def retry_page(db: Session, job: ImportJob, page_no: int) -> None:
    page = next((p for p in job.pages if p.page_no == page_no), None)
    if page is None:
        raise ImportError_("page_not_found")
    if page.status != "failed":
        raise ImportError_("page_not_failed")
    page.status, page.error = "pending", None
    job.status = "queued"
    job.pages_done = sum(1 for p in job.pages if p.status in ("done", "failed"))
    job.finished_at = None
    db.commit()
    _wakeup.set()


def delete_job_files(job_id: uuid.UUID) -> None:
    shutil.rmtree(job_dir(job_id), ignore_errors=True)


def cleanup_old_jobs() -> None:
    settings = get_settings()
    cutoff = datetime.now(UTC) - timedelta(hours=settings.import_retention_hours)
    with SessionLocal() as db:
        old = db.scalars(select(ImportJob).where(ImportJob.created_at < cutoff)).all()
        for job in old:
            delete_job_files(job.id)
            db.delete(job)
        db.commit()


def recover_interrupted_jobs() -> None:
    """Jobs that were running when the process stopped are queued again (done pages are kept)."""
    with SessionLocal() as db:
        db.execute(text("UPDATE import_jobs SET status='queued' WHERE status='running'"))
        db.commit()


class Worker:
    def __init__(self, threads: int = 1):
        self.threads = threads
        self._stop = threading.Event()
        self._threads: list[threading.Thread] = []

    def start(self) -> None:
        recover_interrupted_jobs()
        for i in range(self.threads):
            t = threading.Thread(target=self._run, name=f"import-worker-{i}", daemon=True)
            t.start()
            self._threads.append(t)

    def stop(self) -> None:
        self._stop.set()
        _wakeup.set()

    def _run(self) -> None:
        last_cleanup = datetime.min.replace(tzinfo=UTC)
        while not self._stop.is_set():
            try:
                now = datetime.now(UTC)
                if now - last_cleanup > timedelta(hours=1):
                    cleanup_old_jobs()
                    last_cleanup = now
                with SessionLocal() as db:
                    job_id = claim_next_job(db)
                if job_id is not None:
                    process_job(job_id)
                    continue
            except Exception:
                log.exception("Import worker error")
            _wakeup.wait(timeout=5)
            _wakeup.clear()
