"""Anonymous, read-only access to recipes through share links."""

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Recipe, ShareLink
from app.recipes_service import to_public
from app.routers.recipes import photo_response
from app.schemas import PublicRecipeOut
from app.security.tokens import hash_token

router = APIRouter(prefix="/api/public", tags=["public"])


def _recipe_for_token(db: Session, token: str) -> Recipe:
    if not (20 <= len(token) <= 100):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "not_found")
    link = db.scalar(select(ShareLink).where(ShareLink.token_hash == hash_token(token)))
    now = datetime.now(UTC)
    if link is None or link.revoked_at is not None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "not_found")
    if link.expires_at is not None:
        exp = link.expires_at if link.expires_at.tzinfo else link.expires_at.replace(tzinfo=UTC)
        if exp < now:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "not_found")
    recipe = db.get(Recipe, link.recipe_id)
    if recipe is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "not_found")
    return recipe


@router.get("/{token}", response_model=PublicRecipeOut)
def public_recipe(token: str, response: Response, db: Session = Depends(get_db)) -> PublicRecipeOut:
    response.headers["X-Robots-Tag"] = "noindex, nofollow"
    return to_public(_recipe_for_token(db, token))


@router.get("/{token}/photo")
def public_photo(token: str, db: Session = Depends(get_db)):
    resp = photo_response(_recipe_for_token(db, token))
    resp.headers["X-Robots-Tag"] = "noindex, nofollow"
    return resp
