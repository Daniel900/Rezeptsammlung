"""Schema of what the AI model must return for one page. Parsing is lenient but bounded."""

from typing import Any

from pydantic import BaseModel, Field, field_validator


def _s(value: Any, max_len: int) -> str:
    if value is None:
        return ""
    if isinstance(value, (int, float)):
        value = f"{value:g}" if isinstance(value, float) else str(value)
    if not isinstance(value, str):
        value = str(value)
    return value.strip()[:max_len]


def _minutes(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        v = int(float(str(value).strip().split()[0].replace(",", ".")))
    except (ValueError, IndexError):
        return None
    return v if 0 <= v <= 100_000 else None


class ExtractedIngredient(BaseModel):
    section: str = ""
    quantity: str = ""
    unit: str = ""
    name: str = ""
    note: str = ""

    @field_validator("section", mode="before")
    @classmethod
    def _sec(cls, v: Any) -> str:
        return _s(v, 100)

    @field_validator("quantity", "unit", mode="before")
    @classmethod
    def _short(cls, v: Any) -> str:
        return _s(v, 50)

    @field_validator("name", "note", mode="before")
    @classmethod
    def _mid(cls, v: Any) -> str:
        return _s(v, 200)


class ExtractedStep(BaseModel):
    section: str = ""
    text: str = ""

    @field_validator("section", mode="before")
    @classmethod
    def _sec(cls, v: Any) -> str:
        return _s(v, 100)

    @field_validator("text", mode="before")
    @classmethod
    def _text(cls, v: Any) -> str:
        return _s(v, 5000)


class ExtractedRecipe(BaseModel):
    title: str = ""
    description: str = ""
    servings: str = ""
    prep_time_minutes: int | None = None
    cook_time_minutes: int | None = None
    tags: list[str] = Field(default_factory=list)
    ingredients: list[ExtractedIngredient] = Field(default_factory=list)
    steps: list[ExtractedStep] = Field(default_factory=list)
    notes: str = ""
    uncertain: list[str] = Field(default_factory=list)
    continues_previous: bool = False
    continues_on_next_page: bool = False

    @field_validator("title", mode="before")
    @classmethod
    def _title(cls, v: Any) -> str:
        return _s(v, 200)

    @field_validator("servings", mode="before")
    @classmethod
    def _servings(cls, v: Any) -> str:
        return _s(v, 50)

    @field_validator("description", "notes", mode="before")
    @classmethod
    def _long(cls, v: Any) -> str:
        return _s(v, 20_000)

    @field_validator("prep_time_minutes", "cook_time_minutes", mode="before")
    @classmethod
    def _mins(cls, v: Any) -> int | None:
        return _minutes(v)

    @field_validator("tags", mode="before")
    @classmethod
    def _tags(cls, v: Any) -> list[str]:
        if not isinstance(v, list):
            return []
        out = [_s(t, 50).lower() for t in v if _s(t, 50)]
        return list(dict.fromkeys(out))[:10]

    @field_validator("uncertain", mode="before")
    @classmethod
    def _uncertain(cls, v: Any) -> list[str]:
        if not isinstance(v, list):
            return []
        return [_s(t, 300) for t in v if _s(t, 300)][:30]

    @field_validator("ingredients", mode="before")
    @classmethod
    def _ings(cls, v: Any) -> list:
        if not isinstance(v, list):
            return []
        out = []
        for item in v[:300]:
            if isinstance(item, str):
                item = {"name": item}
            if isinstance(item, (dict, ExtractedIngredient)):
                out.append(item)
        return out

    @field_validator("steps", mode="before")
    @classmethod
    def _steps(cls, v: Any) -> list:
        if not isinstance(v, list):
            return []
        out = []
        for item in v[:200]:
            if isinstance(item, str):
                item = {"text": item}
            if isinstance(item, (dict, ExtractedStep)):
                out.append(item)
        return out

    def cleaned(self) -> "ExtractedRecipe":
        self.ingredients = [i for i in self.ingredients if i.name]
        self.steps = [s for s in self.steps if s.text]
        return self

    def is_empty(self) -> bool:
        return not (self.title or self.ingredients or self.steps)


class PageResult(BaseModel):
    recipes: list[ExtractedRecipe] = Field(default_factory=list, max_length=30)

    @field_validator("recipes", mode="before")
    @classmethod
    def _recipes(cls, v: Any) -> list:
        if isinstance(v, dict):
            return [v]
        if not isinstance(v, list):
            return []
        return [r for r in v if isinstance(r, (dict, ExtractedRecipe))][:30]

    def cleaned(self) -> "PageResult":
        self.recipes = [r.cleaned() for r in self.recipes]
        self.recipes = [r for r in self.recipes if not r.is_empty()]
        return self
