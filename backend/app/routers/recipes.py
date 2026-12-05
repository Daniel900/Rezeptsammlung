import secrets
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, Response, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.audit import audit
from app.config import get_settings
from app.db import get_db
from app.deps import get_current_user
from app.images import UnsupportedFile, detect_kind, encode_jpeg, load_image
from app.models import Recipe, RecipeShare, User
from app.permissions import get_recipe_or_404, visible_recipes_query
from app.recipes_service import apply_recipe_data, create_recipe, to_out, to_summary
from app.schemas import RecipeIn, RecipeList, RecipeOut

router = APIRouter(prefix="/api/recipes", tags=["recipes"])


def _escape_like(s: str) -> str:
    return s.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


@router.get("", response_model=RecipeList)
def list_recipes(
    scope: Literal["all", "mine", "shared", "users"] = "all",
    q: str = Query(default="", max_length=100),
    tag: str = Query(default="", max_length=50),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RecipeList:
    stmt = visible_recipes_query(user)
    if scope == "mine":
        stmt = stmt.where(Recipe.owner_id == user.id)
    elif scope == "shared":
        shared_ids = select(RecipeShare.recipe_id).where(RecipeShare.user_id == user.id)
        stmt = stmt.where(Recipe.id.in_(shared_ids), Recipe.owner_id != user.id)
    elif scope == "users":
        stmt = stmt.where(Recipe.visibility == "users", Recipe.owner_id != user.id)
    if q.strip():
        pattern = f"%{_escape_like(q.strip())}%"
        stmt = stmt.where(or_(Recipe.title.ilike(pattern, escape="\\"), Recipe.description.ilike(pattern, escape="\\")))
    if tag.strip():
        stmt = stmt.where(Recipe.tags.any(tag.strip().lower()))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    recipes = db.scalars(stmt.order_by(Recipe.updated_at.desc()).limit(limit).offset(offset)).all()
    return RecipeList(items=[to_summary(r, user) for r in recipes], total=total)


@router.get("/tags", response_model=list[str])
def list_tags(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[str]:
    sub = visible_recipes_query(user).subquery()
    tag = func.unnest(sub.c.tags).label("tag")
    rows = db.execute(select(tag).select_from(sub).distinct().order_by("tag").limit(500)).scalars()
    return list(rows)


@router.post("", response_model=RecipeOut, status_code=201)
def create(
    data: RecipeIn, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> RecipeOut:
    recipe = create_recipe(db, user, data)
    audit(db, "recipe_created", request=request, user_id=user.id, target=str(recipe.id))
    db.commit()
    db.refresh(recipe)
    return to_out(recipe, user)


@router.get("/{recipe_id}", response_model=RecipeOut)
def get(recipe_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> RecipeOut:
    return to_out(get_recipe_or_404(db, recipe_id, user), user)


@router.put("/{recipe_id}", response_model=RecipeOut)
def update(
    recipe_id: uuid.UUID, data: RecipeIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> RecipeOut:
    recipe = get_recipe_or_404(db, recipe_id, user, "edit")
    apply_recipe_data(recipe, data)
    if data.visibility is not None and recipe.owner_id == user.id:  # only the owner may change visibility
        recipe.visibility = data.visibility
    db.commit()
    db.refresh(recipe)
    return to_out(recipe, user)


@router.delete("/{recipe_id}", status_code=204)
def delete(
    recipe_id: uuid.UUID, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> None:
    recipe = get_recipe_or_404(db, recipe_id, user, "manage")
    photo_id = recipe.photo_id
    db.delete(recipe)
    audit(db, "recipe_deleted", request=request, user_id=user.id, target=str(recipe_id))
    db.commit()
    if photo_id:
        _photo_path(photo_id).unlink(missing_ok=True)


# ---------- Photo ----------
def _photo_path(photo_id: str):
    if not photo_id.isalnum():
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "bad_photo")
    return get_settings().photo_dir / f"{photo_id}.jpg"


def photo_response(recipe: Recipe) -> FileResponse:
    if not recipe.photo_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "not_found")
    path = _photo_path(recipe.photo_id)
    if not path.exists():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "not_found")
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=3600"})


@router.get("/{recipe_id}/photo")
def get_photo(recipe_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return photo_response(get_recipe_or_404(db, recipe_id, user))


@router.put("/{recipe_id}/photo", response_model=RecipeOut)
async def upload_photo(
    recipe_id: uuid.UUID,
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RecipeOut:
    recipe = get_recipe_or_404(db, recipe_id, user, "edit")
    data = await file.read()
    try:
        if detect_kind(data) == "pdf":
            raise UnsupportedFile("unsupported_file_type")
        img = load_image(data, get_settings().photo_max_edge)
    except UnsupportedFile as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e)) from None
    photo_id = secrets.token_hex(16)
    settings = get_settings()
    settings.photo_dir.mkdir(parents=True, exist_ok=True)
    _photo_path(photo_id).write_bytes(encode_jpeg(img))
    old = recipe.photo_id
    recipe.photo_id = photo_id
    db.commit()
    if old:
        _photo_path(old).unlink(missing_ok=True)
    db.refresh(recipe)
    return to_out(recipe, user)


@router.delete("/{recipe_id}/photo", status_code=204)
def delete_photo(recipe_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    recipe = get_recipe_or_404(db, recipe_id, user, "edit")
    old = recipe.photo_id
    recipe.photo_id = None
    db.commit()
    if old:
        _photo_path(old).unlink(missing_ok=True)
    return Response(status_code=204)
