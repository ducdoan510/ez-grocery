from datetime import date, timedelta


def test_inventory_merge_adjust_logs_and_brainstorm(client):
    assert client.post(
        "/api/auth/dev-login", json={"email": "home@example.com", "name": "Home Cook"}
    ).status_code == 200
    kid = client.get("/api/kitchens").json()[0]["id"]

    # Add eggs twice -> merges quantity automatically
    first = client.post(
        f"/api/kitchens/{kid}/inventory",
        json={"name": "Eggs", "quantity": 4, "unit": "pcs", "location": "Fridge"},
    ).json()
    second = client.post(
        f"/api/kitchens/{kid}/inventory",
        json={"name": "eggs", "quantity": 6, "unit": "pcs", "location": "Fridge"},
    ).json()
    assert second["id"] == first["id"]
    assert second["quantity"] == 10

    # Adjust quantity on demand
    adj = client.post(
        f"/api/kitchens/{kid}/inventory/{first['id']}/adjust",
        json={"delta": -3, "note": "Breakfast"},
    ).json()
    assert adj["quantity"] == 7

    # Add expiring tomatoes & scallions -> Tomato & Egg Stir-Fry should rank near top
    soon = (date.today() + timedelta(days=1)).isoformat()
    client.post(
        f"/api/kitchens/{kid}/inventory",
        json={"name": "Tomatoes", "quantity": 4, "unit": "pcs", "expires_on": soon},
    )
    client.post(
        f"/api/kitchens/{kid}/inventory",
        json={"name": "Green Onions", "quantity": 3, "unit": "stalk"},
    )

    logs = client.get(f"/api/kitchens/{kid}/inventory/logs").json()
    assert len(logs) >= 4

    brain = client.get(f"/api/kitchens/{kid}/brainstorm?prioritize_expiring=true").json()
    assert brain["inventory_count"] == 3
    assert "Tomatoes" in brain["expiring_soon_items"]

    top_dish = brain["dishes"][0]
    assert top_dish["title"] == "Tomato & Egg Stir-Fry"
    assert top_dish["match_percent"] == 100
    assert top_dish["missing_count"] == 0
    assert "Tomatoes" in top_dish["expiring_matches"]

    # Save that catalog dish into My Recipes
    saved = client.post(
        f"/api/kitchens/{kid}/recipes",
        json={
            "title": top_dish["title"],
            "description": top_dish["description"],
            "instructions": top_dish["instructions"],
            "servings": top_dish["servings"],
            "prep_minutes": top_dish["prep_minutes"],
            "tags": top_dish["tags"],
            "source": "catalog",
            "ingredients": [
                {
                    "name": ing["name"],
                    "quantity": ing["quantity"],
                    "unit": ing["unit"],
                    "optional": ing["optional"],
                }
                for ing in top_dish["ingredients"]
            ],
        },
    )
    assert saved.status_code == 201
    assert saved.json()["match_percent"] == 100

    # Brainstorm should now show it as "saved" without duplicating the catalog entry
    brain2 = client.get(f"/api/kitchens/{kid}/brainstorm").json()
    matching_titles = [d for d in brain2["dishes"] if d["title"] == "Tomato & Egg Stir-Fry"]
    assert len(matching_titles) == 1
    assert matching_titles[0]["source"] == "saved"
