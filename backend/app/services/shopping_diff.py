from collections import defaultdict

from app.models import InventoryItem, Recipe
from app.schemas import IngredientDiffOut, RecipeDiffResponse
from app.services.units import (
    convert_quantity,
    format_qty,
    guess_category,
    normalize_ingredient_name,
    normalize_unit,
    round_qty,
    unit_family,
)


def index_inventory(inventory: list[InventoryItem]) -> dict[str, list[InventoryItem]]:
    by_norm: dict[str, list[InventoryItem]] = defaultdict(list)
    for item in inventory:
        if item.quantity > 0:
            by_norm[item.normalized_name].append(item)
    return by_norm


def pantry_summary_for_name(
    inventory_by_norm: dict[str, list[InventoryItem]],
    normalized_name: str,
) -> str | None:
    entries = inventory_by_norm.get(normalized_name)
    if not entries:
        return None
    # Group compatible units together for a concise display
    grouped: list[tuple[float, str]] = []
    for entry in entries:
        merged = False
        for idx, (qty, u) in enumerate(grouped):
            conv = convert_quantity(entry.quantity, entry.unit, u)
            if conv is not None:
                grouped[idx] = (qty + conv, u)
                merged = True
                break
        if not merged:
            grouped.append((entry.quantity, normalize_unit(entry.unit)))
    return ", ".join(format_qty(q, u) for q, u in grouped)


def compute_recipe_shopping_diff(
    selections: list[tuple[Recipe, float]],
    inventory: list[InventoryItem],
) -> RecipeDiffResponse:
    """Compute exact ingredient shortfall across one or more recipes vs. kitchen inventory."""
    inventory_by_norm = index_inventory(inventory)

    # Aggregate required ingredients by (normalized_name, unit_family) so compatible units merge
    aggregated: dict[tuple[str, str], dict] = {}

    for recipe, multiplier in selections:
        for ing in recipe.ingredients:
            norm = ing.normalized_name or normalize_ingredient_name(ing.name)
            req_unit = normalize_unit(ing.unit)
            req_qty = ing.quantity * multiplier
            fam = unit_family(req_unit)
            key = (norm, fam)

            if key not in aggregated:
                aggregated[key] = {
                    "name": ing.name,
                    "normalized_name": norm,
                    "required_quantity": req_qty,
                    "required_unit": req_unit,
                    "optional": ing.optional,
                    "recipe_titles": [recipe.title],
                }
            else:
                slot = aggregated[key]
                converted = convert_quantity(req_qty, req_unit, slot["required_unit"])
                if converted is not None:
                    slot["required_quantity"] += converted
                else:
                    slot["required_quantity"] += req_qty
                slot["optional"] = slot["optional"] and ing.optional
                if recipe.title not in slot["recipe_titles"]:
                    slot["recipe_titles"].append(recipe.title)

    diff_items: list[IngredientDiffOut] = []
    in_stock_count = 0
    need_to_buy_count = 0
    unit_mismatch_count = 0

    for slot in aggregated.values():
        norm = slot["normalized_name"]
        req_qty = round_qty(slot["required_quantity"])
        req_unit = slot["required_unit"]
        inv_entries = inventory_by_norm.get(norm, [])
        category = inv_entries[0].category if inv_entries else guess_category(slot["name"])

        if not inv_entries:
            diff_items.append(
                IngredientDiffOut(
                    name=slot["name"],
                    normalized_name=norm,
                    required_quantity=req_qty,
                    required_unit=req_unit,
                    have_quantity=0.0,
                    have_unit=None,
                    buy_quantity=req_qty,
                    buy_unit=req_unit,
                    status="missing",
                    category=category,
                    optional=slot["optional"],
                    recipe_titles=slot["recipe_titles"],
                    note="Not in pantry",
                )
            )
            need_to_buy_count += 1
            continue

        # Sum all inventory entries convertible to req_unit
        compatible_total = 0.0
        has_compatible = False
        incompatible_entries: list[InventoryItem] = []

        for entry in inv_entries:
            conv = convert_quantity(entry.quantity, entry.unit, req_unit)
            if conv is not None:
                compatible_total += conv
                has_compatible = True
            else:
                incompatible_entries.append(entry)

        if has_compatible:
            have_qty = round_qty(compatible_total)
            shortfall = round_qty(max(0.0, req_qty - have_qty))
            if shortfall <= 0:
                diff_items.append(
                    IngredientDiffOut(
                        name=slot["name"],
                        normalized_name=norm,
                        required_quantity=req_qty,
                        required_unit=req_unit,
                        have_quantity=have_qty,
                        have_unit=req_unit,
                        buy_quantity=0.0,
                        buy_unit=req_unit,
                        status="in_stock",
                        category=category,
                        optional=slot["optional"],
                        recipe_titles=slot["recipe_titles"],
                        note=f"Covered ({format_qty(have_qty, req_unit)} on hand)",
                    )
                )
                in_stock_count += 1
            else:
                diff_items.append(
                    IngredientDiffOut(
                        name=slot["name"],
                        normalized_name=norm,
                        required_quantity=req_qty,
                        required_unit=req_unit,
                        have_quantity=have_qty,
                        have_unit=req_unit,
                        buy_quantity=shortfall,
                        buy_unit=req_unit,
                        status="need_more",
                        category=category,
                        optional=slot["optional"],
                        recipe_titles=slot["recipe_titles"],
                        note=f"Have {format_qty(have_qty, req_unit)}, need {format_qty(req_qty, req_unit)}",
                    )
                )
                need_to_buy_count += 1
        else:
            # Inventory has this ingredient, but in a different unit family (e.g. bottle vs tbsp)
            first = incompatible_entries[0]
            have_summary = pantry_summary_for_name(inventory_by_norm, norm) or format_qty(
                first.quantity, first.unit
            )
            diff_items.append(
                IngredientDiffOut(
                    name=slot["name"],
                    normalized_name=norm,
                    required_quantity=req_qty,
                    required_unit=req_unit,
                    have_quantity=round_qty(first.quantity),
                    have_unit=normalize_unit(first.unit),
                    buy_quantity=req_qty,
                    buy_unit=req_unit,
                    status="unit_mismatch",
                    category=category,
                    optional=slot["optional"],
                    recipe_titles=slot["recipe_titles"],
                    note=f"Have {have_summary}; recipe asks for {format_qty(req_qty, req_unit)} — check pantry",
                )
            )
            unit_mismatch_count += 1

    # Order: missing & need_more first, then unit_mismatch, then in_stock
    order = {"missing": 0, "need_more": 1, "unit_mismatch": 2, "in_stock": 3}
    diff_items.sort(key=lambda item: (item.optional, order[item.status], item.name.lower()))

    return RecipeDiffResponse(
        items=diff_items,
        in_stock_count=in_stock_count,
        need_to_buy_count=need_to_buy_count,
        unit_mismatch_count=unit_mismatch_count,
    )


def compute_recipe_readiness(
    recipe: Recipe,
    inventory_by_norm: dict[str, list[InventoryItem]],
) -> tuple[int, int, int]:
    """Return (matched_count, required_count, match_percent) for quick recipe card badges."""
    required = [ing for ing in recipe.ingredients if not ing.optional]
    if not required:
        required = list(recipe.ingredients)
    if not required:
        return 0, 0, 0

    matched = 0
    for ing in required:
        norm = ing.normalized_name or normalize_ingredient_name(ing.name)
        entries = inventory_by_norm.get(norm)
        if entries:
            matched += 1
    pct = round((matched / len(required)) * 100)
    return matched, len(required), pct
