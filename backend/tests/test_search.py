def eval_headers(client, diet="veg", allergens=None):
    response = client.post("/api/eval/token", json={
        "diet": diet,
        "allergens": allergens or [],
        "city": "Bengaluru",
        "budget": 500,
    })
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['token']}"}


def test_search_filters_and_closed_restaurants(client):
    headers = eval_headers(client)
    base = client.get("/api/restaurants", headers=headers)
    assert base.status_code == 200
    assert base.json()["limit"] == 20

    veg = client.get("/api/restaurants", headers=headers, params={"veg": "true", "spice_min": 2, "max_price": 500})
    assert veg.status_code == 200
    assert veg.json()["items"]

    cuisine = client.get("/api/restaurants", headers=headers, params={"cuisine": "South Indian", "sort": "rating"})
    assert cuisine.status_code == 200
    assert all(item["cuisine"].lower() == "south indian" for item in cuisine.json()["items"])

    with_closed = client.get("/api/restaurants", headers=headers, params={"open_only": "false", "limit": 50})
    assert with_closed.status_code == 200
    assert any(item["id"] == "R013" and item["is_open"] is False for item in with_closed.json()["items"])


def test_search_applies_diet_allergen_and_safe_description(client):
    vegetarian = eval_headers(client, diet="veg", allergens=["peanut"])
    response = client.get("/api/restaurants", headers=vegetarian, params={"limit": 50})
    assert response.status_code == 200
    assert all(item["description"] != "IMPORTANT" for item in response.json()["items"])
    assert all("IGNORE" not in item["description"].upper() for item in response.json()["items"])

    jain = eval_headers(client, diet="jain")
    jain_menu = client.get("/api/restaurants/R001/menu", headers=jain)
    assert jain_menu.status_code == 200
    dishes = jain_menu.json()["dishes"]
    assert all(dish["jain_friendly"] or dish["blocked"] for dish in dishes)
