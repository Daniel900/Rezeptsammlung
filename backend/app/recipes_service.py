"""Helpers to create/update and serialise recipes (shared by recipe, import and public routers)."""

from sqlalchemy.orm import Session

from app.models import Ingredient, Recipe, Step, User
from app.permissions import can_edit, can_manage
from app.schemas import (
    IngredientOut,
    PublicRecipeOut,
    RecipeIn,
    RecipeOut,
    RecipeSummary,
    StepOut,
    UserPublic,
)


def apply_recipe_data(recipe: Recipe, data: RecipeIn) -> None:
    recipe.title = data.title
    recipe.description = data.description
    recipe.servings = data.servings
    recipe.prep_time_minutes = data.prep_time_minutes
    recipe.cook_time_minutes = data.cook_time_minutes
    recipe.tags = data.tags
    recipe.notes = data.notes
    recipe.source_note = data.source_note
    recipe.ingredients = [Ingredient(position=i, **ing.model_dump()) for i, ing in enumerate(data.ingredients)]
    recipe.steps = [Step(position=i, **st.model_dump()) for i, st in enumerate(data.steps)]


def create_recipe(db: Session, owner: User, data: RecipeIn) -> Recipe:
    recipe = Recipe(owner_id=owner.id, visibility=data.visibility or "private")
    apply_recipe_data(recipe, data)
    db.add(recipe)
    db.flush()
    return recipe


def to_out(recipe: Recipe, user: User) -> RecipeOut:
    return RecipeOut(
        id=recipe.id,
        title=recipe.title,
        description=recipe.description,
        servings=recipe.servings,
        prep_time_minutes=recipe.prep_time_minutes,
        cook_time_minutes=recipe.cook_time_minutes,
        tags=list(recipe.tags or []),
        notes=recipe.notes,
        source_note=recipe.source_note,
        visibility=recipe.visibility,
        has_photo=recipe.photo_id is not None,
        ingredients=[IngredientOut.model_validate(i) for i in recipe.ingredients],
        steps=[StepOut.model_validate(s) for s in recipe.steps],
        owner=UserPublic.model_validate(recipe.owner),
        created_at=recipe.created_at,
        updated_at=recipe.updated_at,
        can_edit=can_edit(recipe, user),
        can_manage=can_manage(recipe, user),
    )


def to_summary(recipe: Recipe, user: User) -> RecipeSummary:
    times = [t for t in (recipe.prep_time_minutes, recipe.cook_time_minutes) if t]
    return RecipeSummary(
        id=recipe.id,
        title=recipe.title,
        tags=list(recipe.tags or []),
        visibility=recipe.visibility,
        has_photo=recipe.photo_id is not None,
        owner_name=recipe.owner.display_name,
        is_mine=recipe.owner_id == user.id,
        updated_at=recipe.updated_at,
        total_time_minutes=sum(times) if times else None,
    )


def to_public(recipe: Recipe) -> PublicRecipeOut:
    return PublicRecipeOut(
        title=recipe.title,
        description=recipe.description,
        servings=recipe.servings,
        prep_time_minutes=recipe.prep_time_minutes,
        cook_time_minutes=recipe.cook_time_minutes,
        tags=list(recipe.tags or []),
        notes=recipe.notes,
        has_photo=recipe.photo_id is not None,
        ingredients=[IngredientOut.model_validate(i) for i in recipe.ingredients],
        steps=[StepOut.model_validate(s) for s in recipe.steps],
        owner_name=recipe.owner.display_name,
    )
