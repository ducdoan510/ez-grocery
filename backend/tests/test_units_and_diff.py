from app.services.units import (
    convert_quantity,
    normalize_ingredient_name,
    normalize_unit,
)


def test_ingredient_normalization_and_synonyms():
    assert normalize_ingredient_name("  Cherry Tomatoes ") == "tomato"
    assert normalize_ingredient_name("Green Onions") == "scallion"
    assert normalize_ingredient_name("Eggs") == "egg"
    assert normalize_ingredient_name("All-Purpose Flour") == "flour"
    assert normalize_ingredient_name("Strawberries") == "strawberry"


def test_unit_conversions():
    assert normalize_unit("Grams") == "g"
    assert normalize_unit("Tablespoons") == "tbsp"
    assert abs(convert_quantity(1.5, "kg", "g") - 1500.0) < 1e-3
    assert abs(convert_quantity(500, "ml", "l") - 0.5) < 1e-3
    assert abs(convert_quantity(3, "tsp", "tbsp") - 1.0) < 1e-2
    assert convert_quantity(2, "whole", "pcs") == 2.0
    assert convert_quantity(1, "bottle", "tbsp") is None


def test_recipe_shopping_diff_with_conversions_and_mismatch(client):
    res = client.post("/api/auth/dev-login", json={"email": "chef@example.com", "name": "Chef"})
    assert res.status_code == 200
    kitchen_id = client.get("/api/kitchens").json()[0]["id"]

    # Add inventory: 1 kg chicken, 200 g pasta, 1 bottle soy sauce
    client.post(
        f"/api/kitchens/{kitchen_id}/inventory",
        json={"name": "Chicken Breast", "quantity": 1, "unit": "kg", "category": "Protein"},
    )
    client.post(
        f"/api/kitchens/{kitchen_id}/inventory",
        json={"name": "Pasta", "quantity": 200, "unit": "g", "category": "Grains"},
    )
    client.post(
        f"/api/kitchens/{kitchen_id}/inventory",
        json={"name": "Soy Sauce", "quantity": 1, "unit": "bottle", "category": "Spices"},
    )

    rec = client.post(
        f"/api/kitchens/{kitchen_id}/recipes",
        json={
            "title": "Test Stir Fry Pasta",
            "servings": 2,
            "prep_minutes": 20,
            "ingredients": [
                {"name": "Chicken Breast", "quantity": 400, "unit": "g"},
                {"name": "Pasta", "quantity": 500, "unit": "g"},
                {"name": "Soy Sauce", "quantity": 2, "unit": "tbsp"},
                {"name": "Broccoli", "quantity": 1, "unit": "head"},
            ],
        },
    ).json()

    diff_resp = client.post(
        f"/api/kitchens/{kitchen_id}/recipes/check-shopping",
        json={"selections": [{"recipe_id": rec["id"], "multiplier": 1.0}]},
    )
    assert diff_resp.status_code == 200
    diff = diff_resp.json()
    by_name = {i["normalized_name"]: i for i in diff["items"]}

    # Chicken: have 1000g >= 400g -> in_stock
    assert by_name["chicken breast"]["status"] == "in_stock"
    assert by_name["chicken breast"]["buy_quantity"] == 0

    # Pasta: have 200g, need 500g -> need_more 300g
    assert by_name["pasta"]["status"] == "need_more"
    assert by_name["pasta"]["buy_quantity"] == 300
    assert by_name["pasta"]["buy_unit"] == "g"

    # Broccoli: missing -> buy 1 head
    assert by_name["broccoli"]["status"] == "missing"
    assert by_name["broccoli"]["buy_quantity"] == 1

    # Soy sauce: 1 bottle vs 2 tbsp -> unit_mismatch
    assert by_name["soy sauce"]["status"] == "unit_mismatch"

    # Add shortfall to shopping list, check off pasta & broccoli, and move to inventory
    added = client.post(
        f"/api/kitchens/{kitchen_id}/shopping/from-recipes",
        json={"selections": [{"recipe_id": rec["id"], "multiplier": 1.0}]},
    )
    assert added.status_code == 201
    shopping_items = client.get(f"/api/kitchens/{kitchen_id}/shopping").json()
    assert len(shopping_items) == 3  # pasta, broccoli, soy sauce

    for s in shopping_items:
        if s["normalized_name"] in ("pasta", "broccoli"):
            client.patch(
                f"/api/kitchens/{kitchen_id}/shopping/{s['id']}",
                json={"checked": True},
            )

    moved = client.post(f"/api/kitchens/{kitchen_id}/shopping/move-checked-to-inventory").json()
    assert moved["moved_count"] == 2

    inv = {
        i["normalized_name"]: i
        for i in client.get(f"/api/kitchens/{kitchen_id}/inventory").json()
    }
    # Pasta merged 200g + 300g = 500g
    assert inv["pasta"]["quantity"] == 500
    # Broccoli added as 1 head
    assert inv["broccoli"]["quantity"] == 1
