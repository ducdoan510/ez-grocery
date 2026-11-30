from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.deps import get_current_user, get_kitchen_membership
from app.models import InventoryItem, InventoryLog, Recipe, ShoppingItem, User
from app.schemas import (
    InventoryItemOut,
    MoveToInventoryResult,
    RecipeDiffRequest,
    ShoppingBulkAddRequest,
    ShoppingItemCreate,
    ShoppingItemOut,
    ShoppingItemUpdate,
)
from app.services.shopping_diff import (
    compute_recipe_shopping_diff,
    index_inventory,
    pantry_summary_for_name,
)
from app.services.units import (
    convert_quantity,
    guess_category,
    normalize_ingredient_name,
    normalize_unit,
    round_qty,
)

router = APIRouter(prefix="/api/kitchens/{kitchen_id}/shopping", tags=["shopping"])


def _serialize_shopping(
    item: ShoppingItem,
    inventory_by_norm: dict[str, list[InventoryItem]],
) -> ShoppingItemOut:
    return ShoppingItemOut(
        id=item.id,
        kitchen_id=item.kitchen_id,
        name=item.name,
        normalized_name=item.normalized_name,
        quantity=round_qty(item.quantity),
        unit=item.unit,
        category=item.category,
        checked=item.checked,
        source_recipe_id=item.source_recipe_id,
        source_recipe_title=item.source_recipe_title,
        notes=item.notes,
        pantry_have_summary=pantry_summary_for_name(inventory_by_norm, item.normalized_name),
        updated_at=item.updated_at,
    )


def _upsert_shopping_item(
    db: Session,
    *,
    kitchen_id: int,
    user_id: int,
    payload: ShoppingItemCreate,
) -> ShoppingItem:
    clean_name = payload.name.strip()
    norm = normalize_ingredient_name(clean_name)
    unit = normalize_unit(payload.unit)
    category = (
        payload.category
        if payload.category and payload.category != "Other"
        else guess_category(clean_name)
    )

    existing_items = db.scalars(
        select(ShoppingItem).where(
            ShoppingItem.kitchen_id == kitchen_id,
            ShoppingItem.normalized_name == norm,
            ShoppingItem.checked.is_(False),
        )
    ).all()

    for existing in existing_items:
        conv = convert_quantity(payload.quantity, unit, existing.unit)
        if conv is not None:
            existing.quantity = round_qty(existing.quantity + conv)
            if payload.source_recipe_title:
                titles = [
                    t.strip()
                    for t in (existing.source_recipe_title or "").split(",")
                    if t.strip()
                ]
                if payload.source_recipe_title not in titles:
                    titles.append(payload.source_recipe_title)
                existing.source_recipe_title = ", ".join(titles)
            if payload.notes and payload.notes not in existing.notes:
                existing.notes = (
                    f"{existing.notes}; {payload.notes}".strip("; ")
                    if existing.notes
                    else payload.notes
                )
            return existing

    item = ShoppingItem(
        kitchen_id=kitchen_id,
        name=clean_name,
        normalized_name=norm,
        quantity=round_qty(payload.quantity),
        unit=unit,
        category=category,
        checked=False,
        source_recipe_id=payload.source_recipe_id,
        source_recipe_title=payload.source_recipe_title,
        notes=payload.notes.strip(),
        created_by_id=user_id,
    )
    db.add(item)
    db.flush()
    return item


@router.get("", response_model=list[ShoppingItemOut])
def list_shopping_items(
    kitchen_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ShoppingItemOut]:
    get_kitchen_membership(db, kitchen_id, user.id, min_role="viewer")
    items = db.scalars(
        select(ShoppingItem)
        .where(ShoppingItem.kitchen_id == kitchen_id)
        .order_by(ShoppingItem.checked.asc(), ShoppingItem.category.asc(), ShoppingItem.created_at.desc())
    ).all()
    inventory = db.scalars(
        select(InventoryItem).where(InventoryItem.kitchen_id == kitchen_id)
    ).all()
    inv_index = index_inventory(list(inventory))
    return [_serialize_shopping(i, inv_index) for i in items]


@router.post("", response_model=ShoppingItemOut, status_code=status.HTTP_201_CREATED)
def add_shopping_item(
    kitchen_id: int,
    payload: ShoppingItemCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ShoppingItemOut:
    get_kitchen_membership(db, kitchen_id, user.id, min_role="editor")
    item = _upsert_shopping_item(db, kitchen_id=kitchen_id, user_id=user.id, payload=payload)
    db.commit()
    db.refresh(item)
    inventory = db.scalars(
        select(InventoryItem).where(InventoryItem.kitchen_id == kitchen_id)
    ).all()
    return _serialize_shopping(item, index_inventory(list(inventory)))


@router.post("/bulk-add", response_model=list[ShoppingItemOut], status_code=status.HTTP_201_CREATED)
def bulk_add_shopping_items(
    kitchen_id: int,
    payload: ShoppingBulkAddRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ShoppingItemOut]:
    get_kitchen_membership(db, kitchen_id, user.id, min_role="editor")
    touched: list[ShoppingItem] = []
    for entry in payload.items:
        touched.append(_upsert_shopping_item(db, kitchen_id=kitchen_id, user_id=user.id, payload=entry))
    db.commit()
    for item in touched:
        db.refresh(item)
    inventory = db.scalars(
        select(InventoryItem).where(InventoryItem.kitchen_id == kitchen_id)
    ).all()
    inv_index = index_inventory(list(inventory))
    return [_serialize_shopping(i, inv_index) for i in touched]


@router.post("/from-recipes", response_model=list[ShoppingItemOut], status_code=status.HTTP_201_CREATED)
def add_shortfall_from_recipes(
    kitchen_id: int,
    payload: RecipeDiffRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ShoppingItemOut]:
    get_kitchen_membership(db, kitchen_id, user.id, min_role="editor")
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
    diff = compute_recipe_shopping_diff(selections, list(inventory))

    added: list[ShoppingItem] = []
    for d in diff.items:
        if d.status in ("missing", "need_more", "unit_mismatch") and d.buy_quantity > 0:
            recipe_id = payload.selections[0].recipe_id if len(d.recipe_titles) == 1 else None
            added.append(
                _upsert_shopping_item(
                    db,
                    kitchen_id=kitchen_id,
                    user_id=user.id,
                    payload=ShoppingItemCreate(
                        name=d.name,
                        quantity=d.buy_quantity,
                        unit=d.buy_unit,
                        category=d.category,
                        source_recipe_id=recipe_id,
                        source_recipe_title=", ".join(d.recipe_titles),
                        notes=d.note if d.status != "missing" else "",
                    ),
                )
            )
    db.commit()
    for item in added:
        db.refresh(item)
    inv_index = index_inventory(list(inventory))
    return [_serialize_shopping(i, inv_index) for i in added]


@router.patch("/{item_id}", response_model=ShoppingItemOut)
def update_shopping_item(
    kitchen_id: int,
    item_id: int,
    payload: ShoppingItemUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ShoppingItemOut:
    get_kitchen_membership(db, kitchen_id, user.id, min_role="editor")
    item = db.scalar(
        select(ShoppingItem).where(
            ShoppingItem.id == item_id, ShoppingItem.kitchen_id == kitchen_id
        )
    )
    if item is None:
        raise HTTPException(status_code=404, detail="Shopping item not found")

    if payload.name is not None:
        item.name = payload.name.strip()
        item.normalized_name = normalize_ingredient_name(item.name)
    if payload.quantity is not None:
        item.quantity = round_qty(payload.quantity)
    if payload.unit is not None:
        item.unit = normalize_unit(payload.unit)
    if payload.category is not None:
        item.category = payload.category
    if payload.checked is not None:
        item.checked = payload.checked
    if payload.notes is not None:
        item.notes = payload.notes.strip()

    db.commit()
    db.refresh(item)
    inventory = db.scalars(
        select(InventoryItem).where(InventoryItem.kitchen_id == kitchen_id)
    ).all()
    return _serialize_shopping(item, index_inventory(list(inventory)))


@router.delete("/{item_id}")
def delete_shopping_item(
    kitchen_id: int,
    item_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, bool]:
    get_kitchen_membership(db, kitchen_id, user.id, min_role="editor")
    item = db.scalar(
        select(ShoppingItem).where(
            ShoppingItem.id == item_id, ShoppingItem.kitchen_id == kitchen_id
        )
    )
    if item is None:
        raise HTTPException(status_code=404, detail="Shopping item not found")
    db.delete(item)
    db.commit()
    return {"ok": True}


@router.post("/move-checked-to-inventory", response_model=MoveToInventoryResult)
def move_checked_to_inventory(
    kitchen_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MoveToInventoryResult:
    """Move all checked-off shopping list items straight into kitchen inventory."""
    get_kitchen_membership(db, kitchen_id, user.id, min_role="editor")
    checked_items = db.scalars(
        select(ShoppingItem).where(
            ShoppingItem.kitchen_id == kitchen_id,
            ShoppingItem.checked.is_(True),
        )
    ).all()

    if not checked_items:
        return MoveToInventoryResult(moved_count=0, updated_items=[])

    touched_inventory: list[InventoryItem] = []

    for s_item in checked_items:
        candidates = db.scalars(
            select(InventoryItem).where(
                InventoryItem.kitchen_id == kitchen_id,
                InventoryItem.normalized_name == s_item.normalized_name,
            )
        ).all()

        merged_target: InventoryItem | None = None
        for existing in candidates:
            conv = convert_quantity(s_item.quantity, s_item.unit, existing.unit)
            if conv is not None:
                existing.quantity = round_qty(existing.quantity + conv)
                existing.updated_by_id = user.id
                db.add(
                    InventoryLog(
                        kitchen_id=kitchen_id,
                        inventory_item_id=existing.id,
                        item_name=existing.name,
                        action="restocked",
                        delta=round_qty(conv),
                        quantity_after=existing.quantity,
                        unit=existing.unit,
                        note="Moved from shopping list",
                        actor_id=user.id,
                    )
                )
                merged_target = existing
                break

        if merged_target is None:
            default_loc = "Fridge" if s_item.category in ("Dairy", "Protein", "Produce") else "Pantry"
            new_inv = InventoryItem(
                kitchen_id=kitchen_id,
                name=s_item.name,
                normalized_name=s_item.normalized_name,
                quantity=round_qty(s_item.quantity),
                unit=s_item.unit,
                category=s_item.category or guess_category(s_item.name),
                location=default_loc,
                notes="",
                updated_by_id=user.id,
            )
            db.add(new_inv)
            db.flush()
            db.add(
                InventoryLog(
                    kitchen_id=kitchen_id,
                    inventory_item_id=new_inv.id,
                    item_name=new_inv.name,
                    action="restocked",
                    delta=new_inv.quantity,
                    quantity_after=new_inv.quantity,
                    unit=new_inv.unit,
                    note="Moved from shopping list",
                    actor_id=user.id,
                )
            )
            merged_target = new_inv

        if merged_target not in touched_inventory:
            touched_inventory.append(merged_target)
        db.delete(s_item)

    db.commit()
    out_items: list[InventoryItemOut] = []
    for inv in touched_inventory:
        db.refresh(inv)
        out_items.append(
            InventoryItemOut(
                id=inv.id,
                kitchen_id=inv.kitchen_id,
                name=inv.name,
                normalized_name=inv.normalized_name,
                quantity=round_qty(inv.quantity),
                unit=inv.unit,
                category=inv.category,
                location=inv.location,
                expires_on=inv.expires_on,
                notes=inv.notes,
                updated_by_name=user.name,
                updated_at=inv.updated_at,
            )
        )

    return MoveToInventoryResult(moved_count=len(checked_items), updated_items=out_items)


@router.delete("/clear-checked")
def clear_checked_shopping_items(
    kitchen_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    get_kitchen_membership(db, kitchen_id, user.id, min_role="editor")
    checked_items = db.scalars(
        select(ShoppingItem).where(
            ShoppingItem.kitchen_id == kitchen_id,
            ShoppingItem.checked.is_(True),
        )
    ).all()
    count = len(checked_items)
    for item in checked_items:
        db.delete(item)
    db.commit()
    return {"cleared": count}
