"""Central authorization rules for recipes. Every recipe access goes through these functions."""

import uuid

from fastapi import HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session
from sqlalchemy.sql import Select

from app.models import Recipe, RecipeShare, User


def can_view(recipe: Recipe, user: User | None) -> bool:
    if user is None:
        return False  # anonymous access only through share links (see routers/public.py)
    if recipe.owner_id == user.id:
        return True
    if recipe.visibility == "users":
        return True
    return any(s.user_id == user.id for s in recipe.shares)


def can_edit(recipe: Recipe, user: User | None) -> bool:
    if user is None:
        return False
    if recipe.owner_id == user.id:
        return True
    return any(s.user_id == user.id and s.permission == "edit" for s in recipe.shares)


def can_manage(recipe: Recipe, user: User | None) -> bool:
    """Delete, change visibility, manage shares and links: owner only."""
    return user is not None and recipe.owner_id == user.id


def visible_recipes_query(user: User) -> Select:
    shared_ids = select(RecipeShare.recipe_id).where(RecipeShare.user_id == user.id)
    return select(Recipe).where(
        or_(Recipe.owner_id == user.id, Recipe.visibility == "users", Recipe.id.in_(shared_ids))
    )


def get_recipe_or_404(db: Session, recipe_id: uuid.UUID, user: User, action: str = "view") -> Recipe:
    recipe = db.get(Recipe, recipe_id)
    check = {"view": can_view, "edit": can_edit, "manage": can_manage}[action]
    if recipe is None or not can_view(recipe, user):
        # Same answer for "does not exist" and "not allowed to see" (no information leak).
        raise HTTPException(status.HTTP_404_NOT_FOUND, "not_found")
    if not check(recipe, user):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "forbidden")
    return recipe
