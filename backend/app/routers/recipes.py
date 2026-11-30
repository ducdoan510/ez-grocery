import json

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.deps import get_current_user, get_kitchen_membership
from app.models import InventoryItem, Recipe, RecipeIngredient, User
from app.schemas import (
    RecipeCreate,
    RecipeDiffRequest,
    RecipeDiffResponse,
    RecipeIngredientOut,
    RecipeOut,
    RecipeUpdate,
)
from app.services.shopping_diff import (
    compute_recipe_readiness,
    compute_recipe_shopping_diff,
    index_inventory,
)
from app.services.units import normalize_ingredient_name, normalize_unit, round_qty

router = APIRouter(prefix="/api/kitchens/{kitchen_id}/recipes", tags=["recipes"])


def _serialize_recipe(
    recipe: Recipe,
    inventory_by_norm: dict[str, list[InventoryItem]],
) -> RecipeOut:
    try:
        tags = json.loads(recipe.tags_json) if recipe.tags_json else []
    except json.JSONDecodeError:
        tags = []
    matched, required, pct = compute_recipe_readiness(recipe, inventory_by_norm)
    return RecipeOut(
        id=recipe.id,
        kitchen_id=recipe.kitchen_id,
        title=recipe.title,
        description=recipe.description,
        instructions=recipe.instructions,
        servings=recipe.servings,
        prep_minutes=recipe.prep_minutes,
        tags=tags,
        source=recipe.source,
        ingredients=[
            RecipeIngredientOut(
                id=ing.id,
                name=ing.name,
                normalized_name=ing.normalized_name,
                quantity=round_qty(ing.quantity),
                unit=ing.unit,
                optional=ing.optional,
            )
            for ing in recipe.ingredients
        ],
        matched_count=matched,
        required_count=required,
        match_percent=pct,
        updated_at=recipe.updated_at,
    )


@router.get("", response_model=list[RecipeOut])
def list_recipes(
    kitchen_id: int,
    search: str | None = Query(default=None),
    tag: str | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[RecipeOut]:
    get_kitchen_membership(db, kitchen_id, user.id, min_role="viewer")
    recipes = db.scalars(
        select(Recipe)
        .options(joinedload(Recipe.ingredients))
        .where(Recipe.kitchen_id == kitchen_id)
        .order_by(Recipe.updated_at.desc())
    ).unique().all()

    inventory = db.scalars(
        select(InventoryItem).where(InventoryItem.kitchen_id == kitchen_id)
    ).all()
    inv_index = index_inventory(list(inventory))

    result = [_serialize_recipe(r, inv_index) for r in recipes]
    if tag and tag != "All":
        tag_l = tag.strip().lower()
        result = [r for r in result if any(t.lower() == tag_l for t in r.tags)]
    if search:
        q = search.strip().lower()
        result = [
            r
            for r in result
            if q in r.title.lower()
            or q in r.description.lower()
            or any(q in ing.name.lower() for ing in r.ingredients)
        ]
    return result


@router.post("", response_model=RecipeOut, status_code=status.HTTP_201_CREATED)
def create_recipe(
    kitchen_id: int,
    payload: RecipeCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RecipeOut:
    get_kitchen_membership(db, kitchen_id, user.id, min_role="editor")
    clean_tags = [t.strip() for t in payload.tags if t.strip()]
    recipe = Recipe(
        kitchen_id=kitchen_id,
        title=payload.title.strip(),
        description=payload.description.strip(),
        instructions=payload.instructions.strip(),
        servings=payload.servings,
        prep_minutes=payload.prep_minutes,
        tags_json=json.dumps(clean_tags),
        source=payload.source or "custom",
        created_by_id=user.id,
    )
    db.add(recipe)
    db.flush()

    for ing in payload.ingredients:
        clean_name = ing.name.strip()
        db.add(
            RecipeIngredient(
                recipe_id=recipe.id,
                name=clean_name,
                normalized_name=normalize_ingredient_name(clean_name),
                quantity=round_qty(ing.quantity),
                unit=normalize_unit(ing.unit),
                optional=ing.optional,
            )
        )

    db.commit()
    recipe = db.scalar(
        select(Recipe)
        .options(joinedload(Recipe.ingredients))
        .where(Recipe.id == recipe.id)
    )
    inventory = db.scalars(
        select(InventoryItem).where(InventoryItem.kitchen_id == kitchen_id)
    ).all()
    return _serialize_recipe(recipe, index_inventory(list(inventory)))


@router.get("/{recipe_id}", response_model=RecipeOut)
def get_recipe(
    kitchen_id: int,
    recipe_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RecipeOut:
    get_kitchen_membership(db, kitchen_id, user.id, min_role="viewer")
    recipe = db.scalar(
        select(Recipe)
        .options(joinedload(Recipe.ingredients))
        .where(Recipe.id == recipe_id, Recipe.kitchen_id == kitchen_id)
    )
    if recipe is None:
        raise HTTPException(status_code=404, detail="Recipe not found")
    inventory = db.scalars(
        select(InventoryItem).where(InventoryItem.kitchen_id == kitchen_id)
    ).all()
    return _serialize_recipe(recipe, index_inventory(list(inventory)))


@router.put("/{recipe_id}", response_model=RecipeOut)
def update_recipe(
    kitchen_id: int,
    recipe_id: int,
    payload: RecipeUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RecipeOut:
    get_kitchen_membership(db, kitchen_id, user.id, min_role="editor")
    recipe = db.scalar(
        select(Recipe)
        .options(joinedload(Recipe.ingredients))
        .where(Recipe.id == recipe_id, Recipe.kitchen_id == kitchen_id)
    )
    if recipe is None:
        raise HTTPException(status_code=404, detail="Recipe not found")

    if payload.title is not None:
        recipe.title = payload.title.strip()
    if payload.description is not None:
        recipe.description = payload.description.strip()
    if payload.instructions is not None:
        recipe.instructions = payload.instructions.strip()
    if payload.servings is not None:
        recipe.servings = payload.servings
    if payload.prep_minutes is not None:
        recipe.prep_minutes = payload.prep_minutes
    if payload.tags is not None:
        recipe.tags_json = json.dumps([t.strip() for t in payload.tags if t.strip()])
    if payload.ingredients is not None:
        recipe.ingredients.clear()
        db.flush()
        for ing in payload.ingredients:
            clean_name = ing.name.strip()
            recipe.ingredients.append(
                RecipeIngredient(
                    name=clean_name,
                    normalized_name=normalize_ingredient_name(clean_name),
                    quantity=round_qty(ing.quantity),
                    unit=normalize_unit(ing.unit),
                    optional=ing.optional,
                )
            )

    db.commit()
    db.refresh(recipe)
    inventory = db.scalars(
        select(InventoryItem).where(InventoryItem.kitchen_id == kitchen_id)
    ).all()
    return _serialize_recipe(recipe, index_inventory(list(inventory)))


@router.delete("/{recipe_id}")
def delete_recipe(
    kitchen_id: int,
    recipe_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, bool]:
    get_kitchen_membership(db, kitchen_id, user.id, min_role="editor")
    recipe = db.scalar(
        select(Recipe).where(Recipe.id == recipe_id, Recipe.kitchen_id == kitchen_id)
    )
    if recipe is None:
        raise HTTPException(status_code=404, detail="Recipe not found")
    db.delete(recipe)
    db.commit()
    return {"ok": True}


@router.post("/check-shopping", response_model=RecipeDiffResponse)
def check_recipes_against_inventory(
    kitchen_id: int,
    payload: RecipeDiffRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RecipeDiffResponse:
    get_kitchen_membership(db, kitchen_id, user.id, min_role="viewer")
    recipe_ids = [s.recipe_id for s in payload.selections]
    recipes = db.scalars(
        select(Recipe)
        .options(joinedload(Recipe.ingredients))
        .where(Recipe.kitchen_id == kitchen_id, Recipe.id.in_(recipe_ids))
    ).unique().all()
    recipes_by_id = {r.id: r for r in recipes}

    selections: list[tuple[Recipe, float]] = []
    for sel in payload.selections:
        rec = recipes_by_id.get(sel.recipe_id)
        if rec is None:
            raise HTTPException(status_code=404, detail=f"Recipe {sel.recipe_id} not found")
        selections.append((rec, sel.multiplier))

    inventory = db.scalars(
        select(InventoryItem).where(InventoryItem.kitchen_id == kitchen_id)
    ).all()
    return compute_recipe_shopping_diff(selections, list(inventory))
