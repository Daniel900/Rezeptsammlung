import re
import uuid

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit import audit
from app.config import get_settings
from app.db import get_db
from app.deps import get_current_user
from app.importer.pipeline import (
    ImportError_,
    UploadedFile,
    create_job,
    delete_job_files,
    pages_used_last_24h,
    retry_page,
)
from app.models import ImportItem, ImportJob, Recipe, User
from app.recipes_service import create_recipe
from app.schemas import (
    BulkSaveIn,
    BulkSaveOut,
    ImportItemOut,
    ImportItemUpdate,
    ImportJobOut,
    ImportPageOut,
    RecipeIn,
)

router = APIRouter(prefix="/api/imports", tags=["imports"])

_NON_ALNUM = re.compile(r"[^0-9a-zäöüß]+")


def _norm_title(t: str) -> str:
    return _NON_ALNUM.sub("", t.lower())


def _get_job(db: Session, job_id: uuid.UUID, user: User) -> ImportJob:
    job = db.get(ImportJob, job_id)
    if job is None or job.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "not_found")
    return job


def _job_out(db: Session, job: ImportJob, user: User, with_details: bool = True) -> ImportJobOut:
    items_out: list[ImportItemOut] = []
    if with_details:
        own = {
            _norm_title(t): (rid, t)
            for rid, t in db.execute(select(Recipe.id, Recipe.title).where(Recipe.owner_id == user.id))
        }
        for item in job.items:
            dup = []
            if item.status == "pending":
                key = _norm_title(item.recipe.get("title", ""))
                if key and key in own:
                    rid, title = own[key]
                    dup.append({"id": str(rid), "title": title})
            items_out.append(
                ImportItemOut(
                    id=item.id,
                    position=item.position,
                    source_pages=item.source_pages,
                    recipe=item.recipe,
                    status=item.status,
                    edited=item.edited,
                    saved_recipe_id=item.saved_recipe_id,
                    possible_duplicate_of=dup,
                )
            )
    return ImportJobOut(
        id=job.id,
        status=job.status,
        error=job.error,
        source_names=job.source_names,
        pages_total=job.pages_total,
        pages_done=job.pages_done,
        created_at=job.created_at,
        finished_at=job.finished_at,
        pages=[
            ImportPageOut(page_no=p.page_no, source_name=p.source_name, status=p.status, error=p.error)
            for p in job.pages
        ]
        if with_details
        else [],
        items=items_out,
    )


@router.get("/quota")
def quota(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    s = get_settings()
    return {
        "daily_page_limit": s.ai_daily_page_limit,
        "pages_used_24h": pages_used_last_24h(db, user),
        "max_files": s.import_max_files,
        "max_pages": s.import_max_pages,
        "max_upload_mb": s.import_max_upload_mb,
    }


@router.post("", response_model=ImportJobOut, status_code=201)
def upload(
    request: Request,
    files: list[UploadFile] = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ImportJobOut:
    settings = get_settings()
    if len(files) > settings.import_max_files:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "too_many_files")
    uploaded = [
        UploadedFile(
            name=(f.filename or "upload")[:200], data=f.file.read(settings.import_max_upload_mb * 1024 * 1024 + 1)
        )
        for f in files
    ]
    try:
        job = create_job(db, user, uploaded)
    except ImportError_ as e:
        code = str(e)
        http = status.HTTP_429_TOO_MANY_REQUESTS if code == "daily_limit_reached" else status.HTTP_400_BAD_REQUEST
        if code == "payload_too_large":
            http = status.HTTP_413_CONTENT_TOO_LARGE
        raise HTTPException(http, code) from None
    audit(db, "import_created", request=request, user_id=user.id, target=str(job.id), pages=job.pages_total)
    db.commit()
    return _job_out(db, job, user)


@router.get("", response_model=list[ImportJobOut])
def list_jobs(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[ImportJobOut]:
    jobs = db.scalars(
        select(ImportJob).where(ImportJob.user_id == user.id).order_by(ImportJob.created_at.desc()).limit(50)
    ).all()
    return [_job_out(db, j, user, with_details=False) for j in jobs]


@router.get("/{job_id}", response_model=ImportJobOut)
def get_job(job_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _job_out(db, _get_job(db, job_id, user), user)


@router.delete("/{job_id}", status_code=204)
def delete_job(job_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> None:
    job = _get_job(db, job_id, user)
    if job.status == "running":
        raise HTTPException(status.HTTP_409_CONFLICT, "job_running")
    db.delete(job)
    db.commit()
    delete_job_files(job_id)


@router.post("/{job_id}/pages/{page_no}/retry", response_model=ImportJobOut)
def retry(job_id: uuid.UUID, page_no: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    job = _get_job(db, job_id, user)
    if job.status in ("running", "queued"):
        raise HTTPException(status.HTTP_409_CONFLICT, "job_running")
    try:
        retry_page(db, job, page_no)
    except ImportError_ as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e)) from None
    return _job_out(db, job, user)


def _get_item(job: ImportJob, item_id: uuid.UUID) -> ImportItem:
    item = next((i for i in job.items if i.id == item_id), None)
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "not_found")
    return item


@router.put("/{job_id}/items/{item_id}", response_model=ImportJobOut)
def update_item(
    job_id: uuid.UUID,
    item_id: uuid.UUID,
    data: ImportItemUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    job = _get_job(db, job_id, user)
    item = _get_item(job, item_id)
    if item.status != "pending":
        raise HTTPException(status.HTTP_409_CONFLICT, "item_not_pending")
    uncertain = item.recipe.get("uncertain", [])
    item.recipe = {**data.recipe.model_dump(), "uncertain": uncertain}
    item.edited = True
    db.commit()
    return _job_out(db, job, user)


@router.post("/{job_id}/items/{item_id}/discard", response_model=ImportJobOut)
def discard_item(
    job_id: uuid.UUID, item_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    job = _get_job(db, job_id, user)
    item = _get_item(job, item_id)
    if item.status == "saved":
        raise HTTPException(status.HTTP_409_CONFLICT, "item_already_saved")
    item.status = "discarded" if item.status == "pending" else "pending"  # toggle (undo)
    db.commit()
    return _job_out(db, job, user)


@router.post("/{job_id}/merge", response_model=ImportJobOut)
def merge_items(
    job_id: uuid.UUID,
    first: uuid.UUID,
    second: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Append the second draft to the first (e.g. when a page break was not detected)."""
    job = _get_job(db, job_id, user)
    a, b = _get_item(job, first), _get_item(job, second)
    if a.id == b.id or a.status != "pending" or b.status != "pending":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "cannot_merge")
    ra, rb = a.recipe, b.recipe
    a.recipe = {
        **ra,
        "title": ra.get("title") or rb.get("title", ""),
        "ingredients": ra.get("ingredients", []) + rb.get("ingredients", []),
        "steps": ra.get("steps", []) + rb.get("steps", []),
        "notes": "\n\n".join(n for n in (ra.get("notes", ""), rb.get("notes", "")) if n),
        "tags": list(dict.fromkeys(ra.get("tags", []) + rb.get("tags", []))),
        "uncertain": list(dict.fromkeys(ra.get("uncertain", []) + rb.get("uncertain", []))),
    }
    a.source_pages = sorted(set(a.source_pages) | set(b.source_pages))
    a.edited = True
    job.items = [i for i in job.items if i.id != b.id]
    db.commit()
    return _job_out(db, job, user)


@router.post("/{job_id}/save", response_model=BulkSaveOut)
def bulk_save(
    job_id: uuid.UUID,
    data: BulkSaveIn,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BulkSaveOut:
    job = _get_job(db, job_id, user)
    ids: list[uuid.UUID] = []
    for entry in data.items:
        item = _get_item(job, entry.item_id)
        if item.status != "pending":
            raise HTTPException(status.HTTP_409_CONFLICT, "item_not_pending")
        recipe_data: RecipeIn = entry.recipe
        if data.extra_tags:
            recipe_data.tags = list(dict.fromkeys(recipe_data.tags + [t.lower() for t in data.extra_tags]))[:30]
        if data.visibility:
            recipe_data.visibility = data.visibility
        recipe = create_recipe(db, user, recipe_data)
        item.status = "saved"
        item.saved_recipe_id = recipe.id
        ids.append(recipe.id)
    audit(db, "import_saved", request=request, user_id=user.id, target=str(job.id), count=len(ids))
    db.commit()
    if all(i.status != "pending" for i in job.items):
        delete_job_files(job.id)  # originals are not needed anymore
    return BulkSaveOut(recipe_ids=ids)
