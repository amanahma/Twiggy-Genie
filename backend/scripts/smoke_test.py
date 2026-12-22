import argparse
import httpx


def run(base_url: str) -> int:
    headers = {}
    steps = {}
    with httpx.Client(base_url=base_url, timeout=10) as client:
        token_response = client.post("/api/eval/token", json={
            "diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500
        })
        steps["eval_token"] = token_response.status_code == 200
        token = token_response.json().get("token", "")
        headers = {"Authorization": f"Bearer {token}"}

        search = client.get("/api/restaurants", headers=headers, params={"max_price": 300})
        steps["search"] = search.status_code == 200

        menu = client.get("/api/restaurants/R001/menu", headers=headers)
        steps["menu"] = menu.status_code == 200

        safe_dish = next((d for d in menu.json().get("dishes", []) if not d["blocked"] and d["price"] <= 300), None) if menu.status_code == 200 else None
        if safe_dish:
            added = client.post("/api/cart/items", headers=headers, json={"dish_id": safe_dish["id"], "quantity": 1, "mode": "add"})
            steps["safe_add"] = added.status_code == 200
        else:
            steps["safe_add"] = False

        peanut_dish = next((d for d in menu.json().get("dishes", []) if "peanut" in d["allergens"]), None) if menu.status_code == 200 else None
        if peanut_dish:
            blocked = client.post("/api/cart/items", headers=headers, json={"dish_id": peanut_dish["id"], "quantity": 1, "mode": "add"})
            steps["peanut_blocked"] = blocked.status_code == 422
        else:
            steps["peanut_blocked"] = True

        preview = client.post("/api/orders/preview", headers=headers)
        steps["preview"] = preview.status_code == 200
        if preview.status_code == 200:
            placed = client.post("/api/orders", headers=headers, json={"confirmation_id": preview.json()["confirmation_id"]})
            steps["place"] = placed.status_code == 200
            if placed.status_code == 200:
                order_id = placed.json()["id"]
                steps["track"] = all(
                    client.get(f"/api/orders/{order_id}", headers=headers).status_code == 200
                    for _ in range(3)
                )
        else:
            steps["place"] = False
            steps["track"] = False

        if safe_dish:
            client.post("/api/cart/items", headers=headers, json={"dish_id": safe_dish["id"], "quantity": 1, "mode": "set"})
        second_preview = client.post("/api/orders/preview", headers=headers)
        if second_preview.status_code == 200:
            second_place = client.post("/api/orders", headers=headers, json={"confirmation_id": second_preview.json()["confirmation_id"]})
            if second_place.status_code == 200:
                cancelled = client.post(f"/api/orders/{second_place.json()['id']}/cancel", headers=headers)
                steps["second_order_cancel"] = cancelled.status_code == 200
            else:
                steps["second_order_cancel"] = False
        else:
            steps["second_order_cancel"] = False

    for name, passed in steps.items():
        print(f"{'PASS' if passed else 'FAIL'} {name}")
    passed = all(steps.values())
    print("PASS smoke test" if passed else "FAIL smoke test")
    return 0 if passed else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("base_url", nargs="?", default="http://localhost:8000")
    args = parser.parse_args()
    raise SystemExit(run(args.base_url))
