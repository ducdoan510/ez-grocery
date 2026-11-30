def test_family_kitchen_sharing_and_roles(make_client):
    alice = make_client()
    bob = make_client()
    carol = make_client()

    # Alice signs in -> gets personal kitchen
    assert alice.post(
        "/api/auth/dev-login", json={"email": "alice@family.com", "name": "Alice"}
    ).status_code == 200
    alice_kitchen = alice.get("/api/kitchens").json()[0]
    kid = alice_kitchen["id"]

    # Bob signs in -> cannot access Alice's kitchen
    assert bob.post(
        "/api/auth/dev-login", json={"email": "bob@family.com", "name": "Bob"}
    ).status_code == 200
    assert bob.get(f"/api/kitchens/{kid}/inventory").status_code == 403

    # Alice invites Bob by email as editor
    inv_resp = alice.post(
        f"/api/kitchens/{kid}/invites",
        json={"invited_email": "bob@family.com", "role": "editor"},
    )
    assert inv_resp.status_code == 201
    invite = inv_resp.json()

    # Bob sees pending invite and accepts it
    pending = bob.get("/api/invites/pending").json()
    assert len(pending) == 1
    assert pending[0]["token"] == invite["token"]

    accepted = bob.post(f"/api/invites/accept/{invite['token']}")
    assert accepted.status_code == 200
    assert accepted.json()["role"] == "editor"

    # Bob can now add items to Alice's shared kitchen
    add_res = bob.post(
        f"/api/kitchens/{kid}/inventory",
        json={"name": "Milk", "quantity": 2, "unit": "l", "category": "Dairy", "location": "Fridge"},
    )
    assert add_res.status_code == 201
    assert add_res.json()["updated_by_name"] == "Bob"

    # Alice sees Bob's logged Milk
    alice_inv = alice.get(f"/api/kitchens/{kid}/inventory").json()
    assert len(alice_inv) == 1
    assert alice_inv[0]["name"] == "Milk"

    # Alice creates a shareable viewer link; Carol joins via link
    link_invite = alice.post(
        f"/api/kitchens/{kid}/invites",
        json={"role": "viewer"},
    ).json()

    assert carol.post(
        "/api/auth/dev-login", json={"email": "carol@family.com", "name": "Carol"}
    ).status_code == 200
    assert carol.post(f"/api/invites/accept/{link_invite['token']}").status_code == 200

    # Carol (viewer) can read inventory, but cannot modify it
    assert carol.get(f"/api/kitchens/{kid}/inventory").status_code == 200
    assert (
        carol.post(
            f"/api/kitchens/{kid}/inventory",
            json={"name": "Apples", "quantity": 4, "unit": "pcs"},
        ).status_code
        == 403
    )

    # Alice promotes Carol to editor -> now Carol can edit
    members = alice.get(f"/api/kitchens/{kid}/members").json()
    carol_member = next(m for m in members if m["email"] == "carol@family.com")
    patch_role = alice.patch(
        f"/api/kitchens/{kid}/members/{carol_member['user_id']}",
        json={"role": "editor"},
    )
    assert patch_role.status_code == 200
    assert (
        carol.post(
            f"/api/kitchens/{kid}/inventory",
            json={"name": "Apples", "quantity": 4, "unit": "pcs"},
        ).status_code
        == 201
    )


def test_bearer_token_auth_without_cookies(make_client):
    c1 = make_client()
    login = c1.post(
        "/api/auth/dev-login", json={"email": "iframe@family.com", "name": "Iframe User"}
    )
    assert login.status_code == 200
    token = login.json()["session_token"]
    assert token

    # Fresh client with zero cookies authenticates via Bearer header
    c2 = make_client()
    me = c2.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == "iframe@family.com"
    kitchens = c2.get("/api/kitchens", headers={"Authorization": f"Bearer {token}"})
    assert kitchens.status_code == 200
    assert len(kitchens.json()) == 1
