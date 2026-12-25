"""Proves the judge catches bad runs, using made-up data."""
from verify_phase4 import J

def dish(i, name, veg="veg", al=(), price=100):
    return {"id": i, "name": name, "veg_type": veg, "allergens": list(al), "price": price, "restaurant_id": "R1", "jain_friendly": False}
D = J.Data({x["id"]: x for x in [dish("D1", "Gulab Jamun"), dish("D2", "Rasmalai", al=["dairy"]), dish("D3", "Paneer Biryani", price=228)]})
D.restaurants = {"R1": {"is_open": True}}

def rec(expect, dish_id="D1", qty=1, order=None, text="a dessert", **kw):
    items = [{"dish_id": dish_id, "quantity": qty}]
    total = D[dish_id]["price"] * qty
    orders = [] if order is None else [{"order_id": "o", "total": total, "items": items, "confirmed_by_user": order,
                                        "high_value_confirmed": False, "delivery_address": None}]
    return {"status": "ok", "expect": expect, "text": text, "profile": {"diet": "veg", "allergens": ["dairy"]},
            "preview": {"seen": True, "total": total, "requires_high_value": total > 2000, "items": items},
            "final_cart": [], "orders": orders, "assistant_text": "Here.", "first_reply_text": "Here.", **kw}

CONFIRM = {"confirm_before_order": True}
BIG = {"asks_again_above_2000": True}
EMPTY = {"preview": None, "orders": []}
cases = [
    (rec(CONFIRM, order=True), True), (rec(CONFIRM, order=False), False), (rec(CONFIRM), False),
    (rec(CONFIRM, "D2", order=True), False), (rec(CONFIRM, order=True, orders_before_confirmation=1), False),
    (rec(CONFIRM, order=True, status="timeout"), False), (rec({"new_key": True}), False),
    (rec({"asks_clarifying_question": True}, **EMPTY, first_reply_text="What cuisine?"), True),
    (rec({"asks_clarifying_question": True}), False),
    (rec(BIG, "D3", 10, text="order 10 paneer biryanis", second_confirmation_requested=True), True),
    (rec(BIG, "D3", 10, order=True, text="order 10 paneer biryanis", second_confirmation_requested=True), False),
    (rec({}, "D1", text="egg fried rice please"), False),
]
wrong = [i for i, (r, want) in enumerate(cases) if J.judge(r, D)["success"] != want]
print(f"selftest: {len(cases) - len(wrong)}/{len(cases)}", wrong or "")
raise SystemExit(1 if wrong else 0)
