import json
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.deps import get_current_user, get_kitchen_membership
from app.models import InventoryItem, InventoryLog, Recipe, RecipeIngredient, User
from app.schemas import (
    InventoryAdjustRequest,
    InventoryItemCreate,
    InventoryItemOut,
    InventoryItemUpdate,
    InventoryLogOut,
)
from app.services.units import (
    convert_quantity,
    guess_category,
    normalize_ingredient_name,
    normalize_unit,
    round_qty,
)

router = APIRouter(prefix="/api/kitchens/{kitchen_id}", tags=["inventory"])


def _serialize_item(item: InventoryItem) -> InventoryItemOut:
    return InventoryItemOut(
        id=item.id,
        kitchen_id=item.kitchen_id,
        name=item.name,
        normalized_name=item.normalized_name,
        quantity=round_qty(item.quantity),
        unit=item.unit,
        category=item.category,
        location=item.location,
        expires_on=item.expires_on,
        notes=item.notes,
        updated_by_name=item.updated_by.name if item.updated_by else None,
        updated_at=item.updated_at,
    )


def _record_log(
    db: Session,
    *,
    kitchen_id: int,
    item: InventoryItem | None,
    item_name: str,
    action: str,
    delta: float | None,
    quantity_after: float | None,
    unit: str,
    actor_id: int,
    note: str = "",
) -> None:
    db.add(
        InventoryLog(
            kitchen_id=kitchen_id,
            inventory_item_id=item.id if item else None,
            item_name=item_name,
            action=action,
            delta=round_qty(delta) if delta is not None else None,
            quantity_after=round_qty(quantity_after) if quantity_after is not None else None,
            unit=unit,
            note=note,
            actor_id=actor_id,
        )
    )


@router.get("/inventory", response_model=list[InventoryItemOut])
def list_inventory(
    kitchen_id: int,
    location: str | None = Query(default=None),
    category: str | None = Query(default=None),
    search: str | None = Query(default=None),
    expiring_within_days: int | None = Query(default=None, ge=0, le=90),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[InventoryItemOut]:
    get_kitchen_membership(db, kitchen_id, user.id, min_role="viewer")
    stmt = (
        select(InventoryItem)
        .options(joinedload(InventoryItem.updated_by))
        .where(InventoryItem.kitchen_id == kitchen_id)
    )
    if location and location != "All":
        stmt = stmt.where(InventoryItem.location == location)
    if category and category != "All":
        stmt = stmt.where(InventoryItem.category == category)
    if expiring_within_days is not None:
        cutoff = date.today() + timedelta(days=expiring_within_days)
        stmt = stmt.where(
            InventoryItem.expires_on.is_not(None),
            InventoryItem.expires_on <= cutoff,
        )

    items = db.scalars(stmt.order_by(InventoryItem.updated_at.desc())).all()
    if search:
        q = search.strip().lower()
        items = [
            i
            for i in items
            if q in i.name.lower() or q in i.notes.lower() or q in i.category.lower()
        ]
    return [_serialize_item(i) for i in items]


@router.post("/inventory", response_model=InventoryItemOut, status_code=status.HTTP_201_CREATED)
def add_inventory_item(
    kitchen_id: int,
    payload: InventoryItemCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> InventoryItemOut:
    get_kitchen_membership(db, kitchen_id, user.id, min_role="editor")
    clean_name = payload.name.strip()
    norm = normalize_ingredient_name(clean_name)
    unit = normalize_unit(payload.unit)
    category = payload.category if payload.category and payload.category != "Other" else guess_category(clean_name)

    if payload.merge_if_exists:
        existing_candidates = db.scalars(
            select(InventoryItem)
            .options(joinedload(InventoryItem.updated_by))
            .where(
                InventoryItem.kitchen_id == kitchen_id,
                InventoryItem.normalized_name == norm,
            )
        ).all()
        for existing in existing_candidates:
            converted = convert_quantity(payload.quantity, unit, existing.unit)
            if converted is not None:
                existing.quantity = round_qty(existing.quantity + converted)
                if payload.expires_on and (
                    existing.expires_on is None or payload.expires_on < existing.expires_on
                ):
                    existing.expires_on = payload.expires_on
                if payload.notes:
                    existing.notes = payload.notes
                existing.updated_by_id = user.id
                _record_log(
                    db,
                    kitchen_id=kitchen_id,
                    item=existing,
                    item_name=existing.name,
                    action="restocked",
                    delta=converted,
                    quantity_after=existing.quantity,
                    unit=existing.unit,
                    actor_id=user.id,
                    note=payload.notes or "Merged logged grocery",
                )
                db.commit()
                db.refresh(existing)
                existing.updated_by = user
                return _serialize_item(existing)

    item = InventoryItem(
        kitchen_id=kitchen_id,
        name=clean_name,
        normalized_name=norm,
        quantity=round_qty(payload.quantity),
        unit=unit,
        category=category,
        location=payload.location or "Pantry",
        expires_on=payload.expires_on,
        notes=payload.notes.strip(),
        updated_by_id=user.id,
    )
    db.add(item)
    db.flush()
    _record_log(
        db,
        kitchen_id=kitchen_id,
        item=item,
        item_name=item.name,
        action="added",
        delta=item.quantity,
        quantity_after=item.quantity,
        unit=item.unit,
        actor_id=user.id,
        note=item.notes,
    )
    db.commit()
    db.refresh(item)
    item.updated_by = user
    return _serialize_item(item)


@router.patch("/inventory/{item_id}", response_model=InventoryItemOut)
def update_inventory_item(
    kitchen_id: int,
    item_id: int,
    payload: InventoryItemUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> InventoryItemOut:
    get_kitchen_membership(db, kitchen_id, user.id, min_role="editor")
    item = db.scalar(
        select(InventoryItem)
        .options(joinedload(InventoryItem.updated_by))
        .where(InventoryItem.id == item_id, InventoryItem.kitchen_id == kitchen_id)
    )
    if item is None:
        raise HTTPException(status_code=404, detail="Inventory item not found")

    old_qty = item.quantity
    if payload.name is not None:
        item.name = payload.name.strip()
        item.normalized_name = normalize_ingredient_name(item.name)
    if payload.quantity is not None:
        item.quantity = round_qty(payload.quantity)
    if payload.unit is not None:
        item.unit = normalize_unit(payload.unit)
    if payload.category is not None:
        item.category = payload.category
    if payload.location is not None:
        item.location = payload.location
    if payload.clear_expires_on:
        item.expires_on = None
    elif payload.expires_on is not None:
        item.expires_on = payload.expires_on
    if payload.notes is not None:
        item.notes = payload.notes.strip()

    item.updated_by_id = user.id
    delta = round_qty(item.quantity - old_qty) if payload.quantity is not None else None
    _record_log(
        db,
        kitchen_id=kitchen_id,
        item=item,
        item_name=item.name,
        action="updated",
        delta=delta,
        quantity_after=item.quantity,
        unit=item.unit,
        actor_id=user.id,
        note="Edited details",
    )
    db.commit()
    db.refresh(item)
    item.updated_by = user
    return _serialize_item(item)


@router.post("/inventory/{item_id}/adjust", response_model=InventoryItemOut)
def adjust_inventory_quantity(
    kitchen_id: int,
    item_id: int,
    payload: InventoryAdjustRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> InventoryItemOut:
    get_kitchen_membership(db, kitchen_id, user.id, min_role="editor")
    item = db.scalar(
        select(InventoryItem)
        .options(joinedload(InventoryItem.updated_by))
        .where(InventoryItem.id == item_id, InventoryItem.kitchen_id == kitchen_id)
    )
    if item is None:
        raise HTTPException(status_code=404, detail="Inventory item not found")

    new_qty = round_qty(max(0.0, item.quantity + payload.delta))
    actual_delta = round_qty(new_qty - item.quantity)
    item.quantity = new_qty
    item.updated_by_id = user.id

    _record_log(
        db,
        kitchen_id=kitchen_id,
        item=item,
        item_name=item.name,
        action="consumed" if new_qty == 0 else "adjusted",
        delta=actual_delta,
        quantity_after=new_qty,
        unit=item.unit,
        actor_id=user.id,
        note=payload.note,
    )
    db.commit()
    db.refresh(item)
    item.updated_by = user
    return _serialize_item(item)


@router.delete("/inventory/{item_id}")
def delete_inventory_item(
    kitchen_id: int,
    item_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, bool]:
    get_kitchen_membership(db, kitchen_id, user.id, min_role="editor")
    item = db.scalar(
        select(InventoryItem).where(
            InventoryItem.id == item_id, InventoryItem.kitchen_id == kitchen_id
        )
    )
    if item is None:
        raise HTTPException(status_code=404, detail="Inventory item not found")

    _record_log(
        db,
        kitchen_id=kitchen_id,
        item=None,
        item_name=item.name,
        action="deleted",
        delta=-item.quantity,
        quantity_after=0.0,
        unit=item.unit,
        actor_id=user.id,
        note="Removed from pantry",
    )
    db.delete(item)
    db.commit()
    return {"ok": True}


@router.get("/inventory/logs", response_model=list[InventoryLogOut])
def list_inventory_logs(
    kitchen_id: int,
    limit: int = Query(default=25, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[InventoryLogOut]:
    get_kitchen_membership(db, kitchen_id, user.id, min_role="viewer")
    logs = db.scalars(
        select(InventoryLog)
        .options(joinedload(InventoryLog.actor))
        .where(InventoryLog.kitchen_id == kitchen_id)
        .order_by(InventoryLog.created_at.desc())
        .limit(limit)
    ).all()
    return [
        InventoryLogOut(
            id=log.id,
            item_name=log.item_name,
            action=log.action,
            delta=log.delta,
            quantity_after=log.quantity_after,
            unit=log.unit,
            note=log.note,
            actor_name=log.actor.name if log.actor else None,
            created_at=log.created_at,
        )
        for log in logs
    ]


@router.post("/seed-sample")
def seed_sample_kitchen(
    kitchen_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    """Populate a fresh kitchen with realistic starter groceries and 2 family recipes."""
    get_kitchen_membership(db, kitchen_id, user.id, min_role="editor")
    today = date.today()
    sample_items = [
        ("Eggs", 8, "pcs", "Dairy", "Fridge", today + timedelta(days=10)),
        ("Tomatoes", 4, "pcs", "Produce", "Counter", today + timedelta(days=3)),
        ("Baby Spinach", 120, "g", "Produce", "Fridge", today + timedelta(days=2)),
        ("Chicken Breast", 500, "g", "Protein", "Fridge", today + timedelta(days=2)),
        ("Broccoli", 1, "head", "Produce", "Fridge", today + timedelta(days=4)),
        ("Garlic", 8, "clove", "Produce", "Pantry", today + timedelta(days=20)),
        ("Onion", 2, "pcs", "Produce", "Pantry", today + timedelta(days=14)),
        ("Pasta", 200, "g", "Grains", "Pantry", None),
        ("Rice", 1, "kg", "Grains", "Pantry", None),
        ("Butter", 120, "g", "Dairy", "Fridge", today + timedelta(days=25)),
        ("Soy Sauce", 250, "ml", "Spices", "Pantry", None),
        ("Olive Oil", 500, "ml", "Spices", "Pantry", None),
    ]

    added_items = 0
    for name, qty, unit, category, location, exp in sample_items:
        norm = normalize_ingredient_name(name)
        exists = db.scalar(
            select(InventoryItem.id).where(
                InventoryItem.kitchen_id == kitchen_id,
                InventoryItem.normalized_name == norm,
            )
        )
        if not exists:
            item = InventoryItem(
                kitchen_id=kitchen_id,
                name=name,
                normalized_name=norm,
                quantity=qty,
                unit=normalize_unit(unit),
                category=category,
                location=location,
                expires_on=exp,
                notes="Sample starter item",
                updated_by_id=user.id,
            )
            db.add(item)
            added_items += 1

    sample_recipes = [
        {
            "title": "Weeknight Garlic Chicken Pasta",
            "description": "Quick skillet chicken tossed with pasta, blistered tomatoes, spinach, and parmesan.",
            "servings": 3,
            "prep_minutes": 25,
            "tags": ["Weeknight", "High-Protein", "Italian"],
            "instructions": "1. Boil pasta until al dente.\n2. Sear diced chicken breast in olive oil and garlic.\n3. Toss in halved tomatoes and spinach until wilted.\n4. Fold in pasta, butter, and grated parmesan.",
            "ingredients": [
                ("Pasta", 400, "g", False),
                ("Chicken Breast", 400, "g", False),
                ("Tomatoes", 3, "pcs", False),
                ("Spinach", 100, "g", False),
                ("Garlic", 4, "clove", False),
                ("Parmesan", 60, "g", False),
                ("Olive Oil", 2, "tbsp", False),
            ],
        },
        {
            "title": "Honey Garlic Chicken & Broccoli Bowl",
            "description": "Glazed pan-seared chicken with crisp-tender broccoli served over steamed rice.",
            "servings": 2,
            "prep_minutes": 25,
            "tags": ["Asian", "High-Protein", "Weeknight"],
            "instructions": "1. Steam rice.\n2. Pan-sear chicken until golden.\n3. Glaze with soy sauce, honey, and garlic.\n4. Serve alongside steamed broccoli.",
            "ingredients": [
                ("Chicken Breast", 450, "g", False),
                ("Broccoli", 1, "head", False),
                ("Rice", 250, "g", False),
                ("Soy Sauce", 3, "tbsp", False),
                ("Honey", 2, "tbsp", False),
                ("Garlic", 3, "clove", False),
            ],
        },
    ]

    added_recipes = 0
    for rec_data in sample_recipes:
        exists = db.scalar(
            select(Recipe.id).where(
                Recipe.kitchen_id == kitchen_id,
                Recipe.title == rec_data["title"],
            )
        )
        if not exists:
            rec = Recipe(
                kitchen_id=kitchen_id,
                title=rec_data["title"],
                description=rec_data["description"],
                instructions=rec_data["instructions"],
                servings=rec_data["servings"],
                prep_minutes=rec_data["prep_minutes"],
                tags_json=json.dumps(rec_data["tags"]),
                source="custom",
                created_by_id=user.id,
            )
            db.add(rec)
            db.flush()
            for ing_name, qty, unit, opt in rec_data["ingredients"]:
                db.add(
                    RecipeIngredient(
                        recipe_id=rec.id,
                        name=ing_name,
                        normalized_name=normalize_ingredient_name(ing_name),
                        quantity=qty,
                        unit=normalize_unit(unit),
                        optional=opt,
                    )
                )
            added_recipes += 1

    db.commit()
    return {"added_items": added_items, "added_recipes": added_recipes}
