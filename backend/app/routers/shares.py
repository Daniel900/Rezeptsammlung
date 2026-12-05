import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit import audit
from app.config import get_settings
from app.db import get_db
from app.deps import get_current_user
from app.models import RecipeShare, ShareLink, User
from app.permissions import get_recipe_or_404
from app.schemas import (
    ShareLinkIn,
    ShareLinkOut,
    ShareOut,
    ShareUserIn,
    SharingOut,
    UserPublic,
    VisibilityIn,
)
from app.security.tokens import hash_token, new_token

router = APIRouter(prefix="/api/recipes/{recipe_id}/sharing", tags=["sharing"])


def _link_out(link: ShareLink, url: str | None = None) -> ShareLinkOut:
    return ShareLinkOut(
        id=link.id, created_at=link.created_at, expires_at=link.expires_at, revoked_at=link.revoked_at, url=url
    )


def _sharing(db: Session, recipe) -> SharingOut:
    links = db.scalars(
        select(ShareLink)
        .where(ShareLink.recipe_id == recipe.id, ShareLink.revoked_at.is_(None))
        .order_by(ShareLink.created_at.desc())
    )
    return SharingOut(
        visibility=recipe.visibility,
        shares=[ShareOut(user=UserPublic.model_validate(s.user), permission=s.permission) for s in recipe.shares],
        links=[_link_out(link) for link in links],
    )


@router.get("", response_model=SharingOut)
def get_sharing(recipe_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _sharing(db, get_recipe_or_404(db, recipe_id, user, "manage"))


@router.put("/visibility", response_model=SharingOut)
def set_visibility(
    recipe_id: uuid.UUID,
    data: VisibilityIn,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    recipe = get_recipe_or_404(db, recipe_id, user, "manage")
    recipe.visibility = data.visibility
    audit(db, "visibility_changed", request=request, user_id=user.id, target=str(recipe.id), visibility=data.visibility)
    db.commit()
    return _sharing(db, recipe)


@router.post("/users", response_model=SharingOut)
def share_with_user(
    recipe_id: uuid.UUID,
    data: ShareUserIn,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    recipe = get_recipe_or_404(db, recipe_id, user, "manage")
    target = db.scalar(select(User).where(User.email == data.email.lower(), User.is_active))
    if target is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "user_not_found")
    if target.id == recipe.owner_id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "cannot_share_with_owner")
    existing = next((s for s in recipe.shares if s.user_id == target.id), None)
    if existing:
        existing.permission = data.permission
    else:
        recipe.shares.append(RecipeShare(user_id=target.id, permission=data.permission))
    audit(
        db,
        "shared_with_user",
        request=request,
        user_id=user.id,
        target=str(recipe.id),
        with_user=str(target.id),
        permission=data.permission,
    )
    db.commit()
    db.refresh(recipe)
    return _sharing(db, recipe)


@router.delete("/users/{user_id}", response_model=SharingOut)
def unshare_user(
    recipe_id: uuid.UUID,
    user_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    recipe = get_recipe_or_404(db, recipe_id, user, "manage")
    recipe.shares = [s for s in recipe.shares if s.user_id != user_id]
    audit(db, "unshared_user", request=request, user_id=user.id, target=str(recipe.id), with_user=str(user_id))
    db.commit()
    db.refresh(recipe)
    return _sharing(db, recipe)


@router.post("/links", response_model=ShareLinkOut, status_code=201)
def create_link(
    recipe_id: uuid.UUID,
    data: ShareLinkIn,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    recipe = get_recipe_or_404(db, recipe_id, user, "manage")
    token = new_token()
    expires = datetime.now(UTC) + timedelta(days=data.expires_in_days) if data.expires_in_days else None
    link = ShareLink(recipe_id=recipe.id, token_hash=hash_token(token), created_by=user.id, expires_at=expires)
    db.add(link)
    db.flush()
    audit(db, "share_link_created", request=request, user_id=user.id, target=str(recipe.id), link=str(link.id))
    db.commit()
    url = f"{get_settings().public_base_url.rstrip('/')}/s/{token}"
    return _link_out(link, url)


@router.delete("/links/{link_id}", status_code=204)
def revoke_link(
    recipe_id: uuid.UUID,
    link_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    recipe = get_recipe_or_404(db, recipe_id, user, "manage")
    link = db.get(ShareLink, link_id)
    if link is None or link.recipe_id != recipe.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "not_found")
    link.revoked_at = datetime.now(UTC)
    audit(db, "share_link_revoked", request=request, user_id=user.id, target=str(recipe.id), link=str(link.id))
    db.commit()
