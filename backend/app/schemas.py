from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

RoleType = Literal["owner", "editor", "viewer"]
InviteRoleType = Literal["editor", "viewer"]


# --- Auth & Users ---


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    name: str
    avatar_url: str | None = None
    created_at: datetime


class AuthSessionOut(UserOut):
    session_token: str | None = None


class AuthConfigOut(BaseModel):
    google_oauth_enabled: bool
    allow_dev_auth: bool
    ai_providers: list[str]


class DevLoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    name: str | None = Field(default=None, max_length=255)


# --- Kitchens & Family Sharing ---


class KitchenCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)


class KitchenUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=160)


class KitchenMemberOut(BaseModel):
    user_id: int
    email: str
    name: str
    avatar_url: str | None = None
    role: str
    joined_at: datetime


class KitchenOut(BaseModel):
    id: int
    name: str
    role: str
    member_count: int
    inventory_count: int
    recipe_count: int
    unchecked_shopping_count: int
    created_at: datetime


class KitchenInviteCreate(BaseModel):
    invited_email: str | None = Field(default=None, max_length=255)
    role: InviteRoleType = "editor"


class KitchenInviteOut(BaseModel):
    id: int
    kitchen_id: int
    kitchen_name: str
    invited_email: str | None = None
    token: str
    role: str
    invited_by_name: str | None = None
    expires_at: datetime
    accepted_at: datetime | None = None
    created_at: datetime


class MemberRoleUpdate(BaseModel):
    role: RoleType


# --- Inventory ---


class InventoryItemCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    quantity: float = Field(gt=0)
    unit: str = Field(default="pcs", min_length=1, max_length=32)
    category: str = Field(default="Other", max_length=48)
    location: str = Field(default="Pantry", max_length=48)
    expires_on: date | None = None
    notes: str = Field(default="", max_length=500)
    merge_if_exists: bool = True


class InventoryItemUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    quantity: float | None = Field(default=None, ge=0)
    unit: str | None = Field(default=None, min_length=1, max_length=32)
    category: str | None = Field(default=None, max_length=48)
    location: str | None = Field(default=None, max_length=48)
    expires_on: date | None = None
    clear_expires_on: bool = False
    notes: str | None = Field(default=None, max_length=500)


class InventoryAdjustRequest(BaseModel):
    delta: float
    note: str = Field(default="", max_length=300)


class InventoryItemOut(BaseModel):
    id: int
    kitchen_id: int
    name: str
    normalized_name: str
    quantity: float
    unit: str
    category: str
    location: str
    expires_on: date | None = None
    notes: str
    updated_by_name: str | None = None
    updated_at: datetime


class InventoryLogOut(BaseModel):
    id: int
    item_name: str
    action: str
    delta: float | None = None
    quantity_after: float | None = None
    unit: str
    note: str
    actor_name: str | None = None
    created_at: datetime


# --- Recipes ---


class RecipeIngredientIn(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    quantity: float = Field(gt=0)
    unit: str = Field(default="pcs", min_length=1, max_length=32)
    optional: bool = False


class RecipeIngredientOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    normalized_name: str
    quantity: float
    unit: str
    optional: bool


class RecipeCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=600)
    instructions: str = Field(default="")
    servings: int = Field(default=2, ge=1, le=100)
    prep_minutes: int = Field(default=25, ge=1, le=1440)
    tags: list[str] = Field(default_factory=list)
    source: str = Field(default="custom", max_length=32)
    ingredients: list[RecipeIngredientIn] = Field(min_length=1)


class RecipeUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=600)
    instructions: str | None = None
    servings: int | None = Field(default=None, ge=1, le=100)
    prep_minutes: int | None = Field(default=None, ge=1, le=1440)
    tags: list[str] | None = None
    ingredients: list[RecipeIngredientIn] | None = None


class RecipeOut(BaseModel):
    id: int
    kitchen_id: int
    title: str
    description: str
    instructions: str
    servings: int
    prep_minutes: int
    tags: list[str]
    source: str
    ingredients: list[RecipeIngredientOut]
    matched_count: int = 0
    required_count: int = 0
    match_percent: int = 0
    updated_at: datetime


# --- Recipe-vs-Inventory Shopping Diff ---


class RecipeSelection(BaseModel):
    recipe_id: int
    multiplier: float = Field(default=1.0, gt=0, le=20)


class RecipeDiffRequest(BaseModel):
    selections: list[RecipeSelection] = Field(min_length=1)


class IngredientDiffOut(BaseModel):
    name: str
    normalized_name: str
    required_quantity: float
    required_unit: str
    have_quantity: float
    have_unit: str | None = None
    buy_quantity: float
    buy_unit: str
    status: Literal["in_stock", "need_more", "missing", "unit_mismatch"]
    category: str
    optional: bool = False
    recipe_titles: list[str] = Field(default_factory=list)
    note: str = ""


class RecipeDiffResponse(BaseModel):
    items: list[IngredientDiffOut]
    in_stock_count: int
    need_to_buy_count: int
    unit_mismatch_count: int


# --- Brainstorming ---


class BrainstormIngredientOut(BaseModel):
    name: str
    quantity: float
    unit: str
    optional: bool = False
    in_pantry: bool = False
    expiring_soon: bool = False
    have_note: str = ""


class BrainstormDishOut(BaseModel):
    id: str
    saved_recipe_id: int | None = None
    source: Literal["saved", "catalog", "ai"]
    title: str
    description: str
    instructions: str
    servings: int
    prep_minutes: int
    tags: list[str]
    match_percent: int
    matched_count: int
    required_count: int
    missing_count: int
    expiring_matches: list[str] = Field(default_factory=list)
    ingredients: list[BrainstormIngredientOut]


class BrainstormResponse(BaseModel):
    dishes: list[BrainstormDishOut]
    inventory_count: int
    expiring_soon_items: list[str]
    ai_providers: list[str]


class AIBrainstormRequest(BaseModel):
    preferences: str = Field(default="", max_length=500)
    provider: Literal["auto", "gemini", "openai"] = "auto"
    prioritize_expiring: bool = True
    count: int = Field(default=4, ge=1, le=6)


# --- Shopping List ---


class ShoppingItemCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    quantity: float = Field(gt=0)
    unit: str = Field(default="pcs", min_length=1, max_length=32)
    category: str = Field(default="Other", max_length=48)
    source_recipe_id: int | None = None
    source_recipe_title: str | None = None
    notes: str = Field(default="", max_length=400)


class ShoppingBulkAddRequest(BaseModel):
    items: list[ShoppingItemCreate] = Field(min_length=1)


class ShoppingItemUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    quantity: float | None = Field(default=None, gt=0)
    unit: str | None = Field(default=None, min_length=1, max_length=32)
    category: str | None = Field(default=None, max_length=48)
    checked: bool | None = None
    notes: str | None = Field(default=None, max_length=400)


class ShoppingItemOut(BaseModel):
    id: int
    kitchen_id: int
    name: str
    normalized_name: str
    quantity: float
    unit: str
    category: str
    checked: bool
    source_recipe_id: int | None = None
    source_recipe_title: str | None = None
    notes: str
    pantry_have_summary: str | None = None
    updated_at: datetime


class MoveToInventoryResult(BaseModel):
    moved_count: int
    updated_items: list[InventoryItemOut]
