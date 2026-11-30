import json
import re
from datetime import date, timedelta

import httpx

from app.config import settings
from app.models import InventoryItem, Recipe
from app.schemas import BrainstormDishOut, BrainstormIngredientOut, BrainstormResponse
from app.services.catalog_data import CATALOG_DISHES
from app.services.shopping_diff import index_inventory, pantry_summary_for_name
from app.services.units import PANTRY_STAPLES, normalize_ingredient_name, normalize_unit


def _expiring_soon_norms(inventory: list[InventoryItem], days: int = 5) -> set[str]:
    cutoff = date.today() + timedelta(days=days)
    return {
        item.normalized_name
        for item in inventory
        if item.quantity > 0 and item.expires_on is not None and item.expires_on <= cutoff
    }


def _score_dish(
    *,
    dish_id: str,
    saved_recipe_id: int | None,
    source: str,
    title: str,
    description: str,
    instructions: str,
    servings: int,
    prep_minutes: int,
    tags: list[str],
    ingredients: list[dict],
    inventory_by_norm: dict[str, list[InventoryItem]],
    expiring_norms: set[str],
) -> BrainstormDishOut:
    scored_ingredients: list[BrainstormIngredientOut] = []
    required_count = 0
    matched_count = 0
    expiring_matches: list[str] = []

    for ing in ingredients:
        name = ing["name"]
        norm = normalize_ingredient_name(name)
        optional = bool(ing.get("optional", False)) or norm in PANTRY_STAPLES
        in_pantry = norm in inventory_by_norm
        expiring_soon = norm in expiring_norms
        have_note = pantry_summary_for_name(inventory_by_norm, norm) or ""

        if not optional:
            required_count += 1
            if in_pantry:
                matched_count += 1
        if expiring_soon and name not in expiring_matches:
            expiring_matches.append(name)

        scored_ingredients.append(
            BrainstormIngredientOut(
                name=name,
                quantity=float(ing.get("quantity", 1)),
                unit=normalize_unit(str(ing.get("unit", "pcs"))),
                optional=optional,
                in_pantry=in_pantry,
                expiring_soon=expiring_soon,
                have_note=have_note,
            )
        )

    if required_count == 0 and scored_ingredients:
        required_count = len(scored_ingredients)
        matched_count = sum(1 for i in scored_ingredients if i.in_pantry)

    match_percent = round((matched_count / required_count) * 100) if required_count else 0
    missing_count = max(0, required_count - matched_count)

    return BrainstormDishOut(
        id=dish_id,
        saved_recipe_id=saved_recipe_id,
        source=source,  # type: ignore[arg-type]
        title=title,
        description=description,
        instructions=instructions,
        servings=servings,
        prep_minutes=prep_minutes,
        tags=tags,
        match_percent=match_percent,
        matched_count=matched_count,
        required_count=required_count,
        missing_count=missing_count,
        expiring_matches=expiring_matches,
        ingredients=scored_ingredients,
    )


def brainstorm_offline(
    *,
    inventory: list[InventoryItem],
    saved_recipes: list[Recipe],
    source_filter: str = "all",
    prioritize_expiring: bool = True,
    max_missing: int | None = None,
    tag: str | None = None,
    search: str | None = None,
) -> BrainstormResponse:
    inventory_by_norm = index_inventory(inventory)
    expiring_norms = _expiring_soon_norms(inventory)
    expiring_names = sorted(
        {
            item.name
            for item in inventory
            if item.quantity > 0 and item.normalized_name in expiring_norms
        }
    )

    dishes: list[BrainstormDishOut] = []
    saved_titles_lower: set[str] = set()

    if source_filter in ("all", "saved"):
        for rec in saved_recipes:
            saved_titles_lower.add(rec.title.strip().lower())
            try:
                tags = json.loads(rec.tags_json) if rec.tags_json else []
            except json.JSONDecodeError:
                tags = []
            dishes.append(
                _score_dish(
                    dish_id=f"saved-{rec.id}",
                    saved_recipe_id=rec.id,
                    source="saved",
                    title=rec.title,
                    description=rec.description,
                    instructions=rec.instructions,
                    servings=rec.servings,
                    prep_minutes=rec.prep_minutes,
                    tags=tags,
                    ingredients=[
                        {
                            "name": ing.name,
                            "quantity": ing.quantity,
                            "unit": ing.unit,
                            "optional": ing.optional,
                        }
                        for ing in rec.ingredients
                    ],
                    inventory_by_norm=inventory_by_norm,
                    expiring_norms=expiring_norms,
                )
            )

    if source_filter in ("all", "catalog"):
        for cat in CATALOG_DISHES:
            if cat["title"].strip().lower() in saved_titles_lower:
                continue
            dishes.append(
                _score_dish(
                    dish_id=cat["id"],
                    saved_recipe_id=None,
                    source="catalog",
                    title=cat["title"],
                    description=cat["description"],
                    instructions=cat["instructions"],
                    servings=cat["servings"],
                    prep_minutes=cat["prep_minutes"],
                    tags=cat["tags"],
                    ingredients=cat["ingredients"],
                    inventory_by_norm=inventory_by_norm,
                    expiring_norms=expiring_norms,
                )
            )

    # Apply filters
    if max_missing is not None:
        dishes = [d for d in dishes if d.missing_count <= max_missing]
    if tag:
        tag_l = tag.strip().lower()
        dishes = [d for d in dishes if any(t.lower() == tag_l for t in d.tags)]
    if search:
        q = search.strip().lower()
        dishes = [
            d
            for d in dishes
            if q in d.title.lower()
            or q in d.description.lower()
            or any(q in ing.name.lower() for ing in d.ingredients)
        ]

    # Rank: higher match %, optional boost for rescuing expiring ingredients, fewer missing items
    def sort_key(d: BrainstormDishOut):
        exp_boost = len(d.expiring_matches) * 18 if prioritize_expiring else 0
        saved_bonus = 3 if d.source == "saved" else 0
        return (
            -(d.match_percent + exp_boost + saved_bonus),
            d.missing_count,
            -d.matched_count,
            d.prep_minutes,
        )

    dishes.sort(key=sort_key)

    active_inventory_count = sum(1 for item in inventory if item.quantity > 0)
    return BrainstormResponse(
        dishes=dishes,
        inventory_count=active_inventory_count,
        expiring_soon_items=expiring_names,
        ai_providers=settings.ai_providers,
    )


def _extract_json_array(text: str) -> list[dict]:
    cleaned = text.strip()
    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned)
    if fence_match:
        cleaned = fence_match.group(1).strip()
    parsed = json.loads(cleaned)
    if isinstance(parsed, dict) and "dishes" in parsed and isinstance(parsed["dishes"], list):
        return parsed["dishes"]
    if isinstance(parsed, list):
        return parsed
    raise ValueError("AI response did not contain a dish list")


def _build_ai_prompt(
    inventory: list[InventoryItem],
    expiring_names: list[str],
    preferences: str,
    prioritize_expiring: bool,
    count: int,
) -> str:
    pantry_lines = [
        f"- {item.name}: {item.quantity:g} {item.unit}"
        + (f" (expires {item.expires_on.isoformat()})" if item.expires_on else "")
        for item in inventory
        if item.quantity > 0
    ]
    pantry_block = "\n".join(pantry_lines) if pantry_lines else "(empty pantry)"
    exp_line = (
        f"Prioritize using these expiring-soon items: {', '.join(expiring_names)}."
        if prioritize_expiring and expiring_names
        else ""
    )
    pref_line = f"User preferences: {preferences}" if preferences.strip() else ""

    return (
        f"You are a practical home chef. Suggest {count} delicious, realistic home-cooked dishes "
        "based primarily on the user's current pantry inventory below.\n"
        f"{exp_line}\n{pref_line}\n\n"
        f"Current Pantry Inventory:\n{pantry_block}\n\n"
        "Return ONLY valid JSON (no markdown commentary) matching this schema:\n"
        '{"dishes": [{"title": "string", "description": "1-2 sentences", '
        '"servings": 2, "prep_minutes": 25, "tags": ["Quick", "Cuisine"], '
        '"instructions": "1. Step one\\n2. Step two", '
        '"ingredients": [{"name": "exact simple ingredient name", "quantity": 200, "unit": "g", "optional": false}]}]}\n'
        "Use standard units like g, kg, ml, l, tbsp, tsp, cup, pcs, clove, slice, can, bunch. "
        "Match ingredient names closely to the user's pantry names whenever using their items."
    )


async def _call_gemini(prompt: str) -> str:
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{settings.gemini_model}:generateContent"
    )
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(
            url,
            params={"key": settings.gemini_api_key},
            json={
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"responseMimeType": "application/json", "temperature": 0.7},
            },
        )
        resp.raise_for_status()
        data = resp.json()
        return data["candidates"][0]["content"]["parts"][0]["text"]


async def _call_openai(prompt: str) -> str:
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {settings.openai_api_key}"},
            json={
                "model": settings.openai_model,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": "You return concise, practical recipes in strict JSON."},
                    {"role": "user", "content": prompt},
                ],
                "temperature": 0.7,
            },
        )
        resp.raise_for_status()
        data = resp.json()
        return data["choices"][0]["message"]["content"]


async def brainstorm_with_ai(
    *,
    inventory: list[InventoryItem],
    preferences: str = "",
    provider: str = "auto",
    prioritize_expiring: bool = True,
    count: int = 4,
) -> BrainstormResponse:
    available = settings.ai_providers
    chosen = provider
    if chosen == "auto":
        chosen = available[0] if available else ""
    if chosen not in available:
        raise RuntimeError(
            "AI brainstorming is not configured. Set GEMINI_API_KEY or OPENAI_API_KEY in backend/.env."
        )

    inventory_by_norm = index_inventory(inventory)
    expiring_norms = _expiring_soon_norms(inventory)
    expiring_names = sorted(
        {
            item.name
            for item in inventory
            if item.quantity > 0 and item.normalized_name in expiring_norms
        }
    )

    prompt = _build_ai_prompt(inventory, expiring_names, preferences, prioritize_expiring, count)
    raw = await (_call_gemini(prompt) if chosen == "gemini" else _call_openai(prompt))
    raw_dishes = _extract_json_array(raw)

    scored: list[BrainstormDishOut] = []
    for idx, item in enumerate(raw_dishes):
        ingredients = item.get("ingredients") or []
        if not item.get("title") or not ingredients:
            continue
        scored.append(
            _score_dish(
                dish_id=f"ai-{chosen}-{idx}",
                saved_recipe_id=None,
                source="ai",
                title=str(item["title"]),
                description=str(item.get("description", "")),
                instructions=str(item.get("instructions", "")),
                servings=max(1, int(item.get("servings", 2))),
                prep_minutes=max(5, int(item.get("prep_minutes", 25))),
                tags=[str(t) for t in (item.get("tags") or [])][:5],
                ingredients=ingredients,
                inventory_by_norm=inventory_by_norm,
                expiring_norms=expiring_norms,
            )
        )

    scored.sort(key=lambda d: (-d.match_percent, d.missing_count))
    return BrainstormResponse(
        dishes=scored,
        inventory_count=sum(1 for item in inventory if item.quantity > 0),
        expiring_soon_items=expiring_names,
        ai_providers=available,
    )
