"""Stitch per-page extraction results into whole recipes.

A recipe can span several pages, and one page can hold several recipes. The model marks the first
recipe on a page with ``continues_previous`` when it continues the last recipe of the previous page.
"""

from dataclasses import dataclass, field

from app.importer.schema import ExtractedRecipe, PageResult


@dataclass
class MergedItem:
    recipe: ExtractedRecipe
    source_pages: list[int] = field(default_factory=list)


def _ing_key(i) -> tuple:
    return (i.section.lower(), i.quantity.lower(), i.unit.lower(), i.name.lower())


def merge_two(a: ExtractedRecipe, b: ExtractedRecipe) -> ExtractedRecipe:
    seen = {_ing_key(i) for i in a.ingredients}
    ingredients = list(a.ingredients) + [i for i in b.ingredients if _ing_key(i) not in seen]
    return ExtractedRecipe(
        title=a.title or b.title,
        description=a.description or b.description,
        servings=a.servings or b.servings,
        prep_time_minutes=a.prep_time_minutes if a.prep_time_minutes is not None else b.prep_time_minutes,
        cook_time_minutes=a.cook_time_minutes if a.cook_time_minutes is not None else b.cook_time_minutes,
        tags=list(dict.fromkeys(a.tags + b.tags)),
        ingredients=ingredients,
        steps=list(a.steps) + list(b.steps),
        notes="\n\n".join(n for n in (a.notes, b.notes) if n),
        uncertain=list(dict.fromkeys(a.uncertain + b.uncertain)),
        continues_previous=a.continues_previous,
        continues_on_next_page=b.continues_on_next_page,
    )


MISSING_START_NOTE = (
    "Rezept beginnt mitten im Text – der Anfang fehlt evtl. / Recipe starts mid-way, beginning may be missing."
)


def merge_pages(pages: list[tuple[int, PageResult | None]]) -> list[MergedItem]:
    """``pages``: (page_no, result) in page order; result is None for failed/pending pages."""
    items: list[MergedItem] = []
    candidate: MergedItem | None = None  # last recipe of the previous page that may continue

    for page_no, result in sorted(pages, key=lambda p: p[0]):
        if result is None:
            candidate = None  # a gap breaks the chain
            continue
        last_on_page: MergedItem | None = None
        for idx, recipe in enumerate(result.recipes):
            wants_merge = idx == 0 and (
                recipe.continues_previous
                or (not recipe.title and candidate is not None and candidate.recipe.continues_on_next_page)
            )
            if wants_merge and candidate is not None:
                candidate.recipe = merge_two(candidate.recipe, recipe)
                if page_no not in candidate.source_pages:
                    candidate.source_pages.append(page_no)
                last_on_page = candidate
                continue
            if recipe.continues_previous or not recipe.title:
                recipe.uncertain = [MISSING_START_NOTE, *recipe.uncertain]
            item = MergedItem(recipe=recipe, source_pages=[page_no])
            items.append(item)
            last_on_page = item
        candidate = last_on_page
    return items


def to_draft(recipe: ExtractedRecipe) -> dict:
    """Convert to the RecipeIn-compatible dict stored as an import draft."""
    return {
        "title": recipe.title,
        "description": recipe.description,
        "servings": recipe.servings,
        "prep_time_minutes": recipe.prep_time_minutes,
        "cook_time_minutes": recipe.cook_time_minutes,
        "tags": recipe.tags,
        "notes": recipe.notes,
        "source_note": "",
        "visibility": "private",
        "ingredients": [i.model_dump() for i in recipe.ingredients],
        "steps": [s.model_dump() for s in recipe.steps],
        "uncertain": recipe.uncertain,
    }
