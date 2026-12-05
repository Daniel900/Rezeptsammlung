import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints, field_validator

Str50 = Annotated[str, StringConstraints(strip_whitespace=True, max_length=50)]
Str100 = Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)]
Str200 = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]
Str300 = Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)]
Text = Annotated[str, StringConstraints(strip_whitespace=True, max_length=20_000)]
Tag = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]


# ---------- Auth ----------
class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(max_length=256)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    display_name: str
    role: str
    locale: str


class UserPublic(BaseModel):
    """What other users may see about a user (for sharing)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    display_name: str
    email: str


class AcceptInviteIn(BaseModel):
    token: str = Field(min_length=20, max_length=100)
    display_name: Str100 = Field(min_length=1)
    password: str = Field(max_length=256)
    email: EmailStr | None = None
    locale: Literal["de", "en"] = "de"


class ResetPasswordIn(BaseModel):
    token: str = Field(min_length=20, max_length=100)
    password: str = Field(max_length=256)


class ChangePasswordIn(BaseModel):
    current_password: str = Field(max_length=256)
    new_password: str = Field(max_length=256)


class UpdateProfileIn(BaseModel):
    display_name: Str100 | None = Field(default=None, min_length=1)
    locale: Literal["de", "en"] | None = None


class TokenInfoOut(BaseModel):
    kind: str
    email: str | None


# ---------- Admin ----------
class InviteIn(BaseModel):
    email: EmailStr | None = None
    role: Literal["user", "admin"] = "user"


class InviteOut(BaseModel):
    id: uuid.UUID
    email: str | None
    role: str
    created_at: datetime
    expires_at: datetime
    used_at: datetime | None
    revoked_at: datetime | None
    url: str | None = None  # only returned once, right after creation


class AdminUserOut(UserOut):
    is_active: bool
    created_at: datetime


class AdminUserUpdate(BaseModel):
    is_active: bool | None = None
    role: Literal["user", "admin"] | None = None


class ResetLinkOut(BaseModel):
    url: str
    expires_at: datetime


# ---------- Recipes ----------
class IngredientIn(BaseModel):
    section: Str100 = ""
    quantity: Str50 = ""
    unit: Str50 = ""
    name: Str200 = Field(min_length=1)
    note: Str200 = ""


class IngredientOut(IngredientIn):
    model_config = ConfigDict(from_attributes=True)


class StepIn(BaseModel):
    section: Str100 = ""
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)]


class StepOut(StepIn):
    model_config = ConfigDict(from_attributes=True)


class RecipeIn(BaseModel):
    title: Str200 = Field(min_length=1)
    description: Text = ""
    servings: Str50 = ""
    prep_time_minutes: int | None = Field(default=None, ge=0, le=100_000)
    cook_time_minutes: int | None = Field(default=None, ge=0, le=100_000)
    tags: list[Tag] = Field(default_factory=list, max_length=30)
    notes: Text = ""
    source_note: Str300 = ""
    # None = keep current visibility on update ("private" on create)
    visibility: Literal["private", "users"] | None = None
    ingredients: list[IngredientIn] = Field(default_factory=list, max_length=300)
    steps: list[StepIn] = Field(default_factory=list, max_length=200)

    @field_validator("tags")
    @classmethod
    def _dedupe_tags(cls, v: list[str]) -> list[str]:
        seen: dict[str, str] = {}
        for t in v:
            seen.setdefault(t.lower(), t.lower())
        return list(seen.values())


class ShareOut(BaseModel):
    user: UserPublic
    permission: str


class RecipeOut(BaseModel):
    id: uuid.UUID
    title: str
    description: str
    servings: str
    prep_time_minutes: int | None
    cook_time_minutes: int | None
    tags: list[str]
    notes: str
    source_note: str
    visibility: str
    has_photo: bool
    ingredients: list[IngredientOut]
    steps: list[StepOut]
    owner: UserPublic
    created_at: datetime
    updated_at: datetime
    can_edit: bool
    can_manage: bool


class RecipeSummary(BaseModel):
    id: uuid.UUID
    title: str
    tags: list[str]
    visibility: str
    has_photo: bool
    owner_name: str
    is_mine: bool
    updated_at: datetime
    total_time_minutes: int | None


class RecipeList(BaseModel):
    items: list[RecipeSummary]
    total: int


class PublicRecipeOut(BaseModel):
    title: str
    description: str
    servings: str
    prep_time_minutes: int | None
    cook_time_minutes: int | None
    tags: list[str]
    notes: str
    has_photo: bool
    ingredients: list[IngredientOut]
    steps: list[StepOut]
    owner_name: str


# ---------- Sharing ----------
class ShareUserIn(BaseModel):
    email: EmailStr
    permission: Literal["view", "edit"] = "view"


class VisibilityIn(BaseModel):
    visibility: Literal["private", "users"]


class ShareLinkIn(BaseModel):
    expires_in_days: int | None = Field(default=None, ge=1, le=3650)


class ShareLinkOut(BaseModel):
    id: uuid.UUID
    created_at: datetime
    expires_at: datetime | None
    revoked_at: datetime | None
    url: str | None = None  # only returned once, right after creation


class SharingOut(BaseModel):
    visibility: str
    shares: list[ShareOut]
    links: list[ShareLinkOut]


# ---------- Imports ----------
class ImportPageOut(BaseModel):
    page_no: int
    source_name: str
    status: str
    error: str | None


class ImportItemOut(BaseModel):
    id: uuid.UUID
    position: int
    source_pages: list[int]
    recipe: dict
    status: str
    edited: bool
    saved_recipe_id: uuid.UUID | None
    possible_duplicate_of: list[dict] = Field(default_factory=list)


class ImportJobOut(BaseModel):
    id: uuid.UUID
    status: str
    error: str | None
    source_names: list[str]
    pages_total: int
    pages_done: int
    created_at: datetime
    finished_at: datetime | None
    pages: list[ImportPageOut] = Field(default_factory=list)
    items: list[ImportItemOut] = Field(default_factory=list)


class ImportItemUpdate(BaseModel):
    recipe: RecipeIn


class BulkSaveItem(BaseModel):
    item_id: uuid.UUID
    recipe: RecipeIn


class BulkSaveIn(BaseModel):
    items: list[BulkSaveItem] = Field(min_length=1, max_length=200)
    extra_tags: list[Tag] = Field(default_factory=list, max_length=30)
    visibility: Literal["private", "users"] | None = None


class BulkSaveOut(BaseModel):
    recipe_ids: list[uuid.UUID]
