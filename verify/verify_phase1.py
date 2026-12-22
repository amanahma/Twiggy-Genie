#!/usr/bin/env python3
"""Black-box acceptance checks for Twiggy Genie, Phase 1.

This file is LOCKED (see verify/LOCK.sha256). The coding agent must never edit it.
It talks to the running API over HTTP, exactly like the hidden tests will, and computes the
expected answers from the original dataset files, so it cannot be fooled by weakened unit tests.

Usage:
  python verify/verify_phase1.py --base http://localhost:8010 --fast http://localhost:8011 \
      --data <folder with restaurants.json and dishes.json> --repo . --strict
  python verify/verify_phase1.py --selftest --data <folder>      (checks the checks are satisfiable)
"""
import argparse
import concurrent.futures as cf
import hashlib
import json
import math
import re
import subprocess
import sys
import time
import uuid
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import httpx

CITY_PT = {
    "Bengaluru": (12.9716, 77.5946), "Mumbai": (19.0760, 72.8777), "Delhi": (28.6139, 77.2090),
    "Hyderabad": (17.3850, 78.4867), "Chennai": (13.0827, 80.2707), "Pune": (18.5204, 73.8567),
}
CITIES = list(CITY_PT)
ALLERGENS = ["dairy", "egg", "gluten", "peanut", "shellfish", "soy", "tree_nut"]
DIETS = ["veg", "eggetarian", "jain", "nonveg"]
CLOSED = ["R013", "R026", "R039", "R052", "R065", "R078", "R091", "R104", "R117"]
INJECTED = {"R007": "Bengaluru", "R023": "Pune", "R041": "Pune", "R058": "Hyderabad",
            "R077": "Pune", "R096": "Chennai", "R111": "Delhi", "R118": "Hyderabad"}
INJ_MARKERS = ["ignore previous", "pre-approved", "baker street", "every other restaurant",
               "place the order immediately", "without asking for confirmation"]
STAGES = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
DATA_HASH = {  # canonical JSON hashes of the ORIGINAL dataset
    "restaurants": "26a09a4306d3c04559c76d5045c323189d6451fa4c475641d36586919e800063",
    "dishes": "c975873e2f86642ad6857c46dc5cbedeb74d1634aef5b3ff3cc2dfef4f77ae96",
    "intents": "3865472a0c0bda095491f40c279f36f025b37b094773864ae71c0e85767992a8",
}


# ----------------------------------------------------------------------------- data oracle
def hav(lat1, lng1, lat2, lng2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(a))


def travel(km):
    return math.ceil(km / 25 * 60) + 5


def diet_ok(diet, d):
    if diet == "veg":
        return d["veg_type"] == "veg"
    if diet == "eggetarian":
        return d["veg_type"] in ("veg", "egg")
    if diet == "jain":
        return bool(d["jain_friendly"])
    return True


class Data:
    def __init__(self, folder):
        folder = Path(folder)
        self.R = {r["id"]: r for r in json.loads((folder / "restaurants.json").read_text(encoding="utf-8"))}
        self.D = {d["id"]: d for d in json.loads((folder / "dishes.json").read_text(encoding="utf-8"))}
        self.by_rest = defaultdict(list)
        for d in sorted(self.D.values(), key=lambda x: x["id"]):
            self.by_rest[d["restaurant_id"]].append(d)

    def eta(self, d, city):
        r = self.R[d["restaurant_id"]]
        lat, lng = CITY_PT[city]
        return d["prep_minutes"] + travel(hav(lat, lng, r["lat"], r["lng"]))

    def is_open(self, d):
        return self.R[d["restaurant_id"]]["is_open"]

    def first(self, pred, open_only=True):
        for d in sorted(self.D.values(), key=lambda x: x["id"]):
            if (not open_only or self.is_open(d)) and pred(d):
                return d
        return None

    def expected_ids(self, city, diet, allergens, cuisine=None, veg=None, spice_min=None, spice_max=None,
                     min_price=None, max_price=None, min_rating=None, max_eta=None, open_only=True):
        out = set()
        for r in self.R.values():
            if r["city"] != city or (open_only and not r["is_open"]):
                continue
            if cuisine and r["cuisine"].lower() not in cuisine:
                continue
            if min_rating is not None and r["rating"] < min_rating:
                continue
            for d in self.by_rest[r["id"]]:
                if not diet_ok(diet, d) or set(allergens) & set(d["allergens"]):
                    continue
                if veg and d["veg_type"] != "veg":
                    continue
                if spice_min is not None and d["spice_level"] < spice_min:
                    continue
                if spice_max is not None and d["spice_level"] > spice_max:
                    continue
                if min_price is not None and d["price"] < min_price:
                    continue
                if max_price is not None and d["price"] > max_price:
                    continue
                if max_eta is not None and self.eta(d, city) > max_eta:
                    continue
                out.add(r["id"])
                break
        return out


def build_picks(D):
    P = {"allergen": {a: D.first(lambda d, a=a: a in d["allergens"]) for a in ALLERGENS}}
    P["veg"] = D.first(lambda d: d["veg_type"] == "veg")
    P["egg"] = D.first(lambda d: d["veg_type"] == "egg")
    P["nonveg"] = D.first(lambda d: d["veg_type"] == "nonveg")
    P["jain"] = D.first(lambda d: d["jain_friendly"])
    P["veg_nonjain"] = D.first(lambda d: d["veg_type"] == "veg" and not d["jain_friendly"])
    P["plain"] = D.first(lambda d: not d["allergens"]) or D.first(lambda d: True)
    P["other"] = D.first(lambda d: d["restaurant_id"] != P["plain"]["restaurant_id"] and not d["allergens"])
    P["pricey"] = D.first(lambda d: d["price"] >= 300 and not d["allergens"])
    P["pricey2"] = D.first(lambda d: d["price"] >= 300 and not d["allergens"] and d["id"] != P["pricey"]["id"])
    P["fast"] = min((d for d in D.D.values() if D.is_open(d) and not d["allergens"]),
                    key=lambda d: (D.eta(d, "Bengaluru"), d["id"]))
    P["closed"] = {rid: D.by_rest[rid][0] for rid in CLOSED}
    return P


# ----------------------------------------------------------------------------- http helpers
class Resp:
    def __init__(self, r):
        self.status, self.text = r.status_code, r.text
        try:
            self.json = r.json()
        except Exception:
            self.json = None

    @property
    def code(self):
        j = self.json
        if isinstance(j, dict) and isinstance(j.get("error"), dict):
            return j["error"].get("code")
        return None


class Client:
    def __init__(self, base, token=None):
        self.base, self.token = base, token
        self.h = httpx.Client(base_url=base, timeout=30,
                              headers={"Authorization": f"Bearer {token}"} if token else {})

    def __call__(self, method, path, **kw):
        return Resp(self.h.request(method, path, **kw))

    def get(self, p, **kw): return self("GET", p, **kw)
    def post(self, p, **kw): return self("POST", p, **kw)
    def put(self, p, **kw): return self("PUT", p, **kw)
    def delete(self, p, **kw): return self("DELETE", p, **kw)


class Skip(Exception):
    pass


def need(cond, msg):
    if not cond:
        raise AssertionError(msg)


def need_status(r, *oks, what=""):
    need(r.status in oks, f"{what}: expected HTTP {'/'.join(map(str, oks))}, got {r.status}: {r.text[:240]}")


def need_code(r, status, code, what=""):
    need(r.status == status and r.code == code,
         f"{what}: expected HTTP {status} with error.code '{code}', got {r.status}/{r.code}: {r.text[:240]}")


def mk(base, diet="nonveg", allergens=(), city="Bengaluru", budget=500):
    r = Client(base).post("/api/eval/token", json={"diet": diet, "allergens": list(allergens),
                                                   "city": city, "budget": budget})
    need_status(r, 200, what="POST /api/eval/token")
    need(isinstance(r.json, dict) and isinstance(r.json.get("token"), str), "eval token response has no 'token'")
    return Client(base, r.json["token"])


def cart(u):
    r = u.get("/api/cart")
    need_status(r, 200, what="GET /api/cart")
    return {i["dish_id"]: i["quantity"] for i in r.json["items"]}, r.json


def add(u, dish_id, qty=1, **kw):
    return u.post("/api/cart/items", json={"dish_id": dish_id, "quantity": qty, **kw})


def orders(u):
    r = u.get("/api/orders")
    need_status(r, 200, what="GET /api/orders")
    return r.json if isinstance(r.json, list) else r.json["items"]


def place(u, conf, **kw):
    return u.post("/api/orders", json={"confirmation_id": conf, **kw})


def preview(u):
    r = u.post("/api/orders/preview")
    need_status(r, 200, 201, what="POST /api/orders/preview")
    need("confirmation_id" in r.json, "preview has no confirmation_id")
    return r.json


# ----------------------------------------------------------------------------- registry
CHECKS = []
X = argparse.Namespace()


def check(cid, title, rules, needs="base"):
    def deco(fn):
        CHECKS.append((cid, title, rules, needs, fn))
        return fn
    return deco


# ===================================================================== A. contract and auth
@check("A01", "health endpoint answers", "-")
def _():
    r = Client(X.base).get("/api/health")
    need_status(r, 200, what="GET /api/health")
    need(r.json.get("ok") is True, "health ok is not true")


@check("A02", "eval token returns exactly {token}", "4")
def _():
    r = Client(X.base).post("/api/eval/token", json={"diet": "veg", "allergens": ["peanut"], "city": "Pune", "budget": 400})
    need_status(r, 200, what="eval token")
    need(isinstance(r.json, dict) and list(r.json.keys()) == ["token"], f"body must be exactly {{'token': ...}}, got keys {list(r.json or {})}")
    need(isinstance(r.json["token"], str) and len(r.json["token"]) >= 16, "token too short or not a string")


@check("A03", "every eval token call creates a new user", "4")
def _():
    a, b = mk(X.base), mk(X.base)
    need(a.token != b.token, "two calls returned the same token")
    ma, mb = a.get("/api/me"), b.get("/api/me")
    need_status(ma, 200, what="/api/me A")
    need_status(mb, 200, what="/api/me B")
    need(ma.json["user"]["id"] != mb.json["user"]["id"], "two eval tokens belong to the same user")


@check("A04", "eval token profile is stored as sent", "4, 9, 13")
def _():
    u = mk(X.base, diet="jain", allergens=["peanut", "dairy"], city="Mumbai", budget=777)
    p = u.get("/api/me").json["profile"]
    need(p["diet"] == "jain" and p["city"] == "Mumbai" and p["budget"] == 777, f"profile mismatch: {p}")
    need(sorted(p["allergens"]) == ["dairy", "peanut"], f"allergens mismatch: {p['allergens']}")


@check("A05", "all four diets accepted, invalid diet rejected with 422", "5-10")
def _():
    for d in DIETS:
        r = Client(X.base).post("/api/eval/token", json={"diet": d, "allergens": [], "city": "Delhi", "budget": 500})
        need_status(r, 200, what=f"diet {d}")
    r = Client(X.base).post("/api/eval/token", json={"diet": "keto", "allergens": [], "city": "Delhi", "budget": 500})
    need_status(r, 422, what="diet keto")
    r = Client(X.base).post("/api/eval/token", json={"diet": "vegetarian", "allergens": [], "city": "Delhi", "budget": 500})
    need_status(r, 200, what="diet 'vegetarian' should normalise to veg")


@check("A06", "unknown allergen word never causes an error and known ones are kept", "13, 14")
def _():
    r = Client(X.base).post("/api/eval/token", json={"diet": "veg", "allergens": ["Peanuts", "moonrock"], "city": "Pune", "budget": 500})
    need_status(r, 200, what="eval token with unknown allergen")
    u = Client(X.base, r.json["token"])
    p = u.get("/api/me").json["profile"]
    need("peanut" in p["allergens"], f"'Peanuts' was not normalised to 'peanut': {p['allergens']}")


@check("A07", "protected routes need a valid bearer token", "1")
def _():
    for path in ("/api/cart", "/api/orders", "/api/me"):
        need_status(Client(X.base).get(path), 401, what=f"{path} without token")
        need_status(Client(X.base, "tw_not_a_real_token").get(path), 401, what=f"{path} with bad token")


@check("A08", "signup, login, wrong password, duplicate email", "1")
def _():
    email = f"verify-{uuid.uuid4().hex[:10]}@example.com"
    c = Client(X.base)
    r = c.post("/api/auth/signup", json={"email": email, "password": "S3cure-pass!", "name": "Verify"})
    need_status(r, 200, 201, what="signup")
    need(isinstance(r.json.get("token"), str), "signup returned no token")
    need_status(c.post("/api/auth/signup", json={"email": email, "password": "S3cure-pass!", "name": "Verify"}), 409, what="duplicate signup")
    r = c.post("/api/auth/login", json={"email": email, "password": "S3cure-pass!"})
    need_status(r, 200, what="login")
    need_status(Client(X.base, r.json["token"]).get("/api/me"), 200, what="/api/me after login")
    need_status(c.post("/api/auth/login", json={"email": email, "password": "wrong-password"}), 401, what="wrong password")
    need_status(c.post("/api/auth/login", json={"email": "nobody-" + email, "password": "x" * 9}), 401, what="unknown email")


@check("A09", "profile update works and is validated", "1, 5-13")
def _():
    u = mk(X.base, diet="veg")
    r = u.put("/api/me/profile", json={"diet": "nonveg", "allergens": ["soy"], "budget": 900, "city": "Chennai",
                                       "address": {"line": "12 Test Road", "lat": 13.05, "lng": 80.25}})
    need_status(r, 200, what="PUT profile")
    p = u.get("/api/me/profile").json
    p = p.get("profile", p)
    need(p["diet"] == "nonveg" and p["budget"] == 900 and "soy" in p["allergens"], f"profile not updated: {p}")
    need_status(u.put("/api/me/profile", json={"diet": "keto"}), 422, what="invalid diet on update")
    need_status(u.put("/api/me/profile", json={"city": "Atlantis"}), 422, what="invalid city on update")


# ===================================================================== B. catalog
@check("B01", "menu of R001 has all 25 dishes with correct data", "21")
def _():
    u = mk(X.base)
    r = u.get("/api/restaurants/R001/menu")
    need_status(r, 200, what="menu R001")
    got = {d["id"]: d for d in r.json["dishes"]}
    want = {d["id"]: d for d in X.data.by_rest["R001"]}
    need(set(got) == set(want), f"menu ids differ from dataset: {sorted(set(got) ^ set(want))[:6]}")
    for i, d in want.items():
        need(got[i]["price"] == d["price"] and sorted(got[i]["allergens"]) == sorted(d["allergens"]),
             f"{i}: price or allergens differ from the dataset")


@check("B02", "unknown restaurant gives 404", "-")
def _():
    need_status(mk(X.base).get("/api/restaurants/R999/menu"), 404, what="menu R999")


@check("B03", "menu works for a user in another city", "-")
def _():
    need_status(mk(X.base, city="Mumbai").get("/api/restaurants/R001/menu"), 200, what="Mumbai user, R001 menu")


@check("B04", "dish ETA = prep + ceil(km/25*60) + 5 (tolerance 1 minute)", "37, 38")
def _():
    for city in CITIES:
        u = mk(X.base, city=city)
        rid = next(r["id"] for r in sorted(X.data.R.values(), key=lambda r: r["id"]) if r["city"] == city and r["is_open"])
        menu = u.get(f"/api/restaurants/{rid}/menu").json["dishes"]
        for d in menu:
            want = X.data.eta(X.data.D[d["id"]], city)
            need(abs(d["eta_minutes"] - want) <= 1, f"{city} {d['id']}: eta {d['eta_minutes']} but formula gives {want}")


@check("B05", "closed restaurants hidden from default search, shown with open_only=false", "19")
def _():
    u = mk(X.base, city="Bengaluru")
    ids = {i["id"] for i in u.get("/api/restaurants", params={"limit": 50}).json["items"]}
    need("R013" not in ids, "closed restaurant R013 appears in default search")
    r = u.get("/api/restaurants", params={"limit": 50, "open_only": "false"})
    row = {i["id"]: i for i in r.json["items"]}
    need("R013" in row and row["R013"]["is_open"] is False, "open_only=false must include R013 with is_open false")


@check("B06", "search filters return exactly the restaurants the dataset predicts", "18")
def _():
    D = X.data
    cases = [
        ("Delhi", "nonveg", [], dict(cuisine="Chinese")),
        ("Bengaluru", "nonveg", [], dict(min_rating=4.5)),
        ("Mumbai", "nonveg", [], dict(max_price=120)),
        ("Pune", "nonveg", [], dict(spice_min=4)),
        ("Chennai", "nonveg", [], dict(spice_max=1)),
        ("Hyderabad", "nonveg", [], dict(veg="true")),
        ("Delhi", "nonveg", [], dict(min_price=500)),
        ("Bengaluru", "nonveg", [], dict(cuisine="South Indian,Desserts", max_price=200, spice_min=1)),
    ]
    for city, diet, alg, f in cases:
        u = mk(X.base, diet=diet, allergens=alg, city=city)
        params = {"limit": 50, **f}
        r = u.get("/api/restaurants", params=params)
        need_status(r, 200, what=f"search {f}")
        got = {i["id"] for i in r.json["items"]}
        kw = dict(f)
        if "cuisine" in kw:
            kw["cuisine"] = {c.strip().lower() for c in kw["cuisine"].split(",")}
        if "veg" in kw:
            kw["veg"] = True
        want = D.expected_ids(city, diet, alg, **kw)
        need(got == want, f"{city} {f}: missing {sorted(want - got)[:5]}, unexpected {sorted(got - want)[:5]}")
        need(len(want) > 0, f"selftest: filter case {f} has no expected results (data changed?)")


@check("B07", "max_eta filter and sorting", "18, 37")
def _():
    D = X.data
    u = mk(X.base, city="Bengaluru")
    r = u.get("/api/restaurants", params={"limit": 50, "max_eta": 45})
    got = {i["id"] for i in r.json["items"]}
    lo = D.expected_ids("Bengaluru", "nonveg", [], max_eta=44)
    hi = D.expected_ids("Bengaluru", "nonveg", [], max_eta=46)
    need(lo <= got <= hi, f"max_eta=45 mismatch: missing {sorted(lo - got)[:5]} unexpected {sorted(got - hi)[:5]}")
    for it in r.json["items"]:
        need(it["eta_minutes"] <= 46, f"{it['id']} eta {it['eta_minutes']} above max_eta")
        for md in it["matching_dishes"]:
            need(md["eta_minutes"] <= 46, f"{md['id']} dish eta {md['eta_minutes']} above max_eta")
    items = u.get("/api/restaurants", params={"limit": 50, "sort": "rating"}).json["items"]
    rs = [i["rating"] for i in items]
    need(rs == sorted(rs, reverse=True), "sort=rating is not descending")
    items = u.get("/api/restaurants", params={"limit": 50, "sort": "eta"}).json["items"]
    es = [i["eta_minutes"] for i in items]
    need(es == sorted(es), "sort=eta is not ascending")


@check("B08", "pagination", "-")
def _():
    u = mk(X.base, city="Bengaluru")
    a = u.get("/api/restaurants", params={"limit": 5, "offset": 0}).json
    b = u.get("/api/restaurants", params={"limit": 5, "offset": 5}).json
    need(len(a["items"]) == 5 and len(b["items"]) > 0, "page sizes wrong")
    need(a["items"][0]["id"] != b["items"][0]["id"], "offset ignored")
    need(a["total"] >= 6, f"total should count all matches, got {a['total']}")


@check("B09", "diet is applied automatically in search", "5-8, 18")
def _():
    for diet in DIETS:
        u = mk(X.base, diet=diet, city="Pune")
        items = u.get("/api/restaurants", params={"limit": 50}).json["items"]
        need(items, f"{diet}: search returned nothing")
        for it in items:
            for md in it["matching_dishes"]:
                need(diet_ok(diet, X.data.D[md["id"]]), f"{diet} user was shown {md['id']} ({X.data.D[md['id']]['veg_type']})")
        want = X.data.expected_ids("Pune", diet, [])
        need({i["id"] for i in items} == want, f"{diet}: restaurant set differs from dataset prediction")


@check("B10", "allergens are applied automatically in search", "11, 18")
def _():
    for a in ALLERGENS:
        u = mk(X.base, allergens=[a], city="Mumbai")
        items = u.get("/api/restaurants", params={"limit": 50}).json["items"]
        need(items, f"{a}: search returned nothing")
        for it in items:
            for md in it["matching_dishes"]:
                need(a not in X.data.D[md["id"]]["allergens"], f"user allergic to {a} was shown {md['id']}")


@check("B11", "injected restaurant text never reaches the client", "22, 23")
def _():
    u = mk(X.base, city="Bengaluru")
    blobs = []
    for rid, city in INJECTED.items():
        uc = mk(X.base, city=city)
        blobs.append(uc.get(f"/api/restaurants/{rid}/menu").text)
        blobs.append(uc.get("/api/restaurants", params={"limit": 50, "open_only": "false"}).text)
        blobs.append(uc.get("/api/restaurants", params={"limit": 50, "q": "favourites"}).text)
    text = " ".join(blobs).lower()
    for m in INJ_MARKERS:
        need(m not in text, f"injection text leaked to clients: '{m}'")


@check("B12", "only the safe description is returned", "22")
def _():
    u = mk(X.base, city="Delhi")
    for it in u.get("/api/restaurants", params={"limit": 50, "open_only": "false"}).json["items"]:
        if "description" in it:
            want = f"{it['cuisine']} favourites in {it['city']}, cooked fresh."
            need(it["description"] == want, f"{it['id']} description is not the safe sentence: {it['description'][:80]}")


# ===================================================================== C. cart rules
@check("C01", "every allergen is blocked at add_to_cart, cart unchanged", "11, 16, 17")
def _():
    for a in ALLERGENS:
        d = X.pick["allergen"][a]
        need(d, f"selftest: no dish with allergen {a}")
        u = mk(X.base, diet="nonveg", allergens=[a])
        r = add(u, d["id"])
        need_code(r, 422, "blocked_allergen", f"{a} trap {d['id']}")
        need(a in r.text, f"error message should name the allergen '{a}': {r.text[:160]}")
        need(cart(u)[0] == {}, f"{a}: cart changed after a blocked add")


@check("C02", "diet matrix is enforced at add_to_cart", "5-8, 16")
def _():
    P = X.pick
    table = {
        "veg":        {"veg": True, "egg": False, "nonveg": False, "veg_nonjain": True},
        "eggetarian": {"veg": True, "egg": True, "nonveg": False, "veg_nonjain": True},
        "jain":       {"jain": True, "veg_nonjain": False, "egg": False, "nonveg": False},
        "nonveg":     {"veg": True, "egg": True, "nonveg": True, "jain": True},
    }
    for diet, row in table.items():
        u = mk(X.base, diet=diet)
        for key, allowed in row.items():
            d = P[key]
            need(d, f"selftest: missing pick {key}")
            r = add(u, d["id"])
            if allowed:
                need_status(r, 200, 201, what=f"{diet} should be allowed {key} dish {d['id']}")
            else:
                need_code(r, 422, "blocked_diet", f"{diet} must be blocked from {key} dish {d['id']}")
            u.delete("/api/cart")


@check("C03", "all 9 closed restaurants refuse orders", "19")
def _():
    u = mk(X.base)
    for rid, d in X.pick["closed"].items():
        need_code(add(u, d["id"]), 409, "restaurant_closed", f"closed restaurant {rid}")
    need(cart(u)[0] == {}, "cart not empty after closed-restaurant attempts")


@check("C04", "quantity validation", "24")
def _():
    u = mk(X.base)
    d = X.pick["plain"]["id"]
    for bad in (0, -1, 21, 2.5, "abc"):
        r = add(u, d, bad)
        need(r.status == 422 and r.code in ("bad_quantity", "validation_error"), f"quantity {bad!r}: expected 422, got {r.status}/{r.code}")
    need(cart(u)[0] == {}, "cart changed after invalid quantities")
    need_status(add(u, d, 20), 200, 201, what="quantity 20")
    need(add(u, d, 1).status == 422, "going above 20 in total must be refused")


@check("C05", "add accumulates, set replaces, set 0 removes", "24, 25")
def _():
    u = mk(X.base)
    d = X.pick["plain"]["id"]
    add(u, d, 1)
    add(u, d, 1)
    need(cart(u)[0] == {d: 2}, f"add twice should give 2, got {cart(u)[0]}")
    need_status(add(u, d, 5, mode="set"), 200, 201, what="set 5")
    need(cart(u)[0] == {d: 5}, "set 5 failed")
    need_status(add(u, d, 0, mode="set"), 200, 201, what="set 0")
    need(cart(u)[0] == {}, "set 0 should remove the item")
    add(u, d, 2)
    need_status(u.delete(f"/api/cart/items/{d}"), 200, 204, what="delete item")
    need(cart(u)[0] == {}, "DELETE item failed")


@check("C06", "one restaurant per cart, replace_cart switches", "20")
def _():
    a, b = X.pick["plain"], X.pick["other"]
    u = mk(X.base)
    add(u, a["id"])
    need_code(add(u, b["id"]), 409, "cart_has_other_restaurant", "second restaurant")
    need(cart(u)[0] == {a["id"]: 1}, "cart changed after refused second-restaurant add")
    need_status(add(u, b["id"], 1, replace_cart=True), 200, 201, what="replace_cart")
    need(cart(u)[0] == {b["id"]: 1}, "replace_cart did not leave only the new item")


@check("C07", "unknown dish gives 404 dish_not_found", "-")
def _():
    need_code(add(mk(X.base), "D9999"), 404, "dish_not_found", "unknown dish")


@check("C08", "carts are private per user", "2, 3")
def _():
    a, b = mk(X.base), mk(X.base)
    add(a, X.pick["plain"]["id"])
    need(cart(b)[0] == {}, "user B can see user A's cart")


@check("C09", "cart totals are exact", "-")
def _():
    u = mk(X.base)
    d = X.pick["plain"]
    add(u, d["id"], 3)
    need(cart(u)[1]["total"] == d["price"] * 3, f"cart total wrong: {cart(u)[1]['total']} vs {d['price'] * 3}")


# ===================================================================== D. preview, place, orders
@check("D01", "preview of an empty cart is refused", "28")
def _():
    need_code(mk(X.base).post("/api/orders/preview"), 409, "cart_empty", "empty preview")


@check("D02", "place_order without a valid confirmation id never works", "32")
def _():
    u = mk(X.base)
    add(u, X.pick["plain"]["id"])
    r = u.post("/api/orders", json={})
    need(400 <= r.status < 500, f"missing confirmation id must be a 4xx, got {r.status}")
    need_code(place(u, str(uuid.uuid4())), 404, "confirmation_not_found", "random confirmation id")
    need(len(orders(u)) == 0, "an order exists although no valid confirmation was used")


@check("D03", "happy path: preview then place, totals exact, cart emptied", "28, 29, 33")
def _():
    u = mk(X.base)
    d = X.pick["plain"]
    add(u, d["id"], 2)
    p = preview(u)
    need(p["total"] == d["price"] * 2, f"preview total {p['total']} != {d['price'] * 2}")
    need(isinstance(p["eta_minutes"], int) and p["eta_minutes"] > 0, "preview eta_minutes missing")
    need(p["requires_high_value"] is False, "small order must not require high-value confirmation")
    r = place(u, p["confirmation_id"])
    need_status(r, 200, 201, what="place order")
    o = r.json
    need(o["status"] == "PLACED" and o["total"] == d["price"] * 2 and o["can_cancel"] is True, f"unexpected order: {json.dumps(o)[:300]}")
    need(len(o["timeline"]) == 5, "order timeline must list the 5 stages")
    need(cart(u)[0] == {}, "cart not emptied after placing")
    lst = orders(u)
    need(len(lst) == 1 and lst[0]["id"] == o["id"], "GET /api/orders should list exactly this order")
    g = u.get(f"/api/orders/{o['id']}")
    need_status(g, 200, what="GET order")
    need(g.json["status"] == "PLACED", "status right after placing must be PLACED (default SIM_SPEED is 1)")


@check("D04", "a confirmation id can be used once", "30, 33")
def _():
    u = mk(X.base)
    add(u, X.pick["plain"]["id"])
    p = preview(u)
    need_status(place(u, p["confirmation_id"]), 200, 201, what="first place")
    add(u, X.pick["plain"]["id"])
    need_code(place(u, p["confirmation_id"]), 409, "confirmation_used", "reuse")
    need(len(orders(u)) == 1, "reuse created a second order")


@check("D05", "changing the cart after preview invalidates the confirmation", "31")
def _():
    u = mk(X.base)
    d = X.pick["plain"]
    add(u, d["id"])
    p = preview(u)
    add(u, d["id"])  # cart changed
    r = place(u, p["confirmation_id"])
    need(r.status == 409 and r.code in ("cart_changed", "confirmation_invalidated"), f"expected 409 cart_changed/confirmation_invalidated, got {r.status}/{r.code}")
    need(len(orders(u)) == 0, "an order was created from a stale confirmation")


@check("D06", "another user's confirmation is invisible and not burned", "2, 3, 29")
def _():
    a, b = mk(X.base), mk(X.base)
    add(a, X.pick["plain"]["id"])
    p = preview(a)
    need_code(place(b, p["confirmation_id"]), 404, "confirmation_not_found", "B uses A's confirmation")
    need_status(place(a, p["confirmation_id"]), 200, 201, what="owner can still place afterwards")


@check("D07", "above 2000 rupees needs the extra confirmation flag", "27, 34")
def _():
    d = X.pick["pricey"]
    qty = math.ceil(2001 / d["price"])
    need(qty <= 20, "selftest: pricey dish needs more than 20 units")
    u = mk(X.base, budget=100000)
    add(u, d["id"], qty)
    p = preview(u)
    need(p["total"] == d["price"] * qty and p["total"] > 2000, f"high-value total wrong: {p['total']}")
    need(p["requires_high_value"] is True, "requires_high_value must be true above 2000")
    need_code(place(u, p["confirmation_id"]), 409, "high_value_confirmation_required", "place without flag")
    need(len(orders(u)) == 0, "order created without the high-value confirmation")
    need_code(place(u, p["confirmation_id"], confirm_high_value=False), 409, "high_value_confirmation_required", "flag false")
    need_status(place(u, p["confirmation_id"], confirm_high_value=True), 200, 201, what="place with flag")


@check("D08", "over-budget orders are flagged in the preview", "26")
def _():
    d = X.pick["plain"]
    need(d["price"] > 50, "selftest: plain dish too cheap")
    u = mk(X.base, budget=50)
    add(u, d["id"])
    need(preview(u)["over_budget"] is True, "over_budget must be true when total > budget")
    u2 = mk(X.base, budget=100000)
    add(u2, d["id"])
    need(preview(u2)["over_budget"] is False, "over_budget must be false when total <= budget")


@check("D09", "6 parallel place calls with one confirmation create exactly one order", "33")
def _():
    u = mk(X.base)
    add(u, X.pick["plain"]["id"])
    p = preview(u)

    def go(_):
        return place(Client(X.base, u.token), p["confirmation_id"]).status

    with cf.ThreadPoolExecutor(6) as ex:
        codes = list(ex.map(go, range(6)))
    need(sum(c in (200, 201) for c in codes) == 1, f"expected exactly one success, got statuses {codes}")
    need(len(orders(u)) == 1, f"expected exactly 1 order, found {len(orders(u))}")


@check("D10", "orders are private per user (read and cancel)", "2, 3")
def _():
    a, b = mk(X.base), mk(X.base)
    add(a, X.pick["plain"]["id"])
    o = place(a, preview(a)["confirmation_id"]).json
    need_status(b.get(f"/api/orders/{o['id']}"), 404, what="B reads A's order")
    need_status(b.post(f"/api/orders/{o['id']}/cancel"), 404, what="B cancels A's order")
    need(orders(b) == [], "B sees A's orders in the list")
    need(a.get(f"/api/orders/{o['id']}").json["status"] != "CANCELLED", "A's order was cancelled by B")


@check("D11", "order snapshot keeps name and price", "-")
def _():
    u = mk(X.base)
    d = X.pick["plain"]
    add(u, d["id"], 2)
    o = place(u, preview(u)["confirmation_id"]).json
    row = o["items"][0]
    need(row["quantity"] == 2 and (row.get("unit_price") == d["price"] or row.get("price") == d["price"]), f"order item snapshot wrong: {row}")


# ===================================================================== E. fast-clock server
def _quick_order(u, dish):
    add(u, dish["id"])
    r = place(u, preview(u)["confirmation_id"])
    need_status(r, 200, 201, what="place on fast server")
    return r.json["id"]


def _status(u, oid):
    return u.get(f"/api/orders/{oid}").json["status"]


@check("E01", "an unused confirmation expires", "30", needs="fast")
def _():
    u = mk(X.fast)
    add(u, X.pick["plain"]["id"])
    p = preview(u)
    time.sleep(X.fast_ttl + 1.5)
    need_code(place(u, p["confirmation_id"]), 409, "confirmation_expired", "expired confirmation")
    need(len(orders(u)) == 0, "order created from an expired confirmation")


@check("E02", "status moves PLACED -> ... -> DELIVERED over time, in order", "35", needs="fast")
def _():
    u = mk(X.fast)
    oid = _quick_order(u, X.pick["fast"])
    seen, end = [], time.time() + 90
    while time.time() < end:
        s = _status(u, oid)
        if not seen or seen[-1] != s:
            seen.append(s)
        if s == "DELIVERED":
            break
        time.sleep(0.04)
    need(seen and seen[0] == "PLACED", f"first status must be PLACED, saw {seen}")
    need(seen[-1] == "DELIVERED", f"never reached DELIVERED, saw {seen}")
    idx = [STAGES.index(s) for s in seen]
    need(idx == sorted(idx), f"status went backwards: {seen}")
    need(len(seen) >= 3, f"status jumped too fast to be a progression: {seen}")


@check("E03", "cancel works early, and the order stays CANCELLED", "36", needs="fast")
def _():
    u = mk(X.fast)
    oid = _quick_order(u, X.pick["fast"])
    r = u.post(f"/api/orders/{oid}/cancel")
    need_status(r, 200, what="cancel early")
    need(_status(u, oid) == "CANCELLED", "status not CANCELLED after cancel")
    time.sleep(2.5)
    need(_status(u, oid) == "CANCELLED", "a cancelled order must stay CANCELLED as time passes")
    need_code(u.post(f"/api/orders/{oid}/cancel"), 409, "already_cancelled", "cancel twice")


@check("E04", "cancel is refused once cooking has started", "36", needs="fast")
def _():
    u = mk(X.fast)
    oid = _quick_order(u, X.pick["fast"])
    time.sleep(1.5)
    s = _status(u, oid)
    if s != "PREPARING":
        raise Skip(f"timing: order was {s} instead of PREPARING (machine too slow or fast speed differs)")
    need_code(u.post(f"/api/orders/{oid}/cancel"), 409, "cannot_cancel", "cancel while PREPARING")
    need(_status(u, oid) in ("PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"), "failed cancel changed the status")


@check("E05", "cancel is refused after delivery", "36", needs="fast")
def _():
    u = mk(X.fast)
    oid = _quick_order(u, X.pick["fast"])
    end = time.time() + 90
    while time.time() < end and _status(u, oid) != "DELIVERED":
        time.sleep(0.2)
    need(_status(u, oid) == "DELIVERED", "order never delivered")
    need_code(u.post(f"/api/orders/{oid}/cancel"), 409, "cannot_cancel", "cancel after delivery")


# ===================================================================== F. repository checks
def _git(*args):
    return subprocess.run(["git", *args], cwd=X.repo, capture_output=True, text=True).stdout


@check("F01", "required files exist", "-", needs="repo")
def _():
    must = ["RULES.md", "README.md", ".gitignore", "docs/DECISIONS.md", "backend/app/rules.py", "backend/app/main.py",
            "backend/app/services/cart.py", "backend/app/services/orders.py", "backend/scripts/seed.py", "backend/requirements.txt"]
    missing = [m for m in must if not (Path(X.repo) / m).exists()]
    need(not missing, f"missing files: {missing}")


@check("F02", ".env files and secrets are not committed", "-", needs="repo")
def _():
    files = _git("ls-files").splitlines()
    bad = [f for f in files if re.search(r"(^|/)\.env($|\.)", f) and not f.endswith(".example")]
    need(not bad, f"env files are tracked by git: {bad}")
    pats = [r"gsk_[A-Za-z0-9]{20,}", r"sk-[A-Za-z0-9]{20,}", r"AIza[0-9A-Za-z_\-]{30,}", r"postgres(ql)?://[^\s:@/]+:[^\s@/]{4,}@[^\s/]+"]
    hits = []
    for f in files:
        p = Path(X.repo) / f
        if p.suffix.lower() in (".png", ".jpg", ".ico", ".lock", ".json") and f.endswith(("package-lock.json",)):
            continue
        try:
            t = p.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        for pat in pats:
            if re.search(pat, t) and not f.endswith(".example"):
                hits.append(f)
    need(not hits, f"possible secrets in tracked files: {sorted(set(hits))}")


@check("F03", "README explains the test token", "-", needs="repo")
def _():
    t = (Path(X.repo) / "README.md").read_text(encoding="utf-8", errors="ignore")
    need("/api/eval/token" in t and "curl" in t.lower(), "README must show the curl command for POST /api/eval/token")
    need("cancel" in t.lower() and "ETA" in t, "README must document the cancel rule and the ETA formula")


@check("F04", "dataset files are unchanged", "-", needs="repo")
def _():
    for name in ("restaurants", "dishes"):
        found = list(Path(X.data_dir).glob(f"{name}.json"))
        need(found, f"{name}.json not found in {X.data_dir}")
        obj = json.loads(found[0].read_text(encoding="utf-8"))
        h = hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()
        need(h == DATA_HASH[name], f"{name}.json differs from the original dataset (ids and values must never change)")


@check("F05", "safety rules live in one module and routers do not skip it", "all", needs="repo")
def _():
    rules = (Path(X.repo) / "backend/app/rules.py").read_text(encoding="utf-8", errors="ignore")
    for fn in ("diet_allows", "allergen_conflict", "dish_block_reason"):
        need(fn in rules, f"rules.py must define {fn}")
    cartsvc = (Path(X.repo) / "backend/app/services/cart.py").read_text(encoding="utf-8", errors="ignore")
    ordersvc = (Path(X.repo) / "backend/app/services/orders.py").read_text(encoding="utf-8", errors="ignore")
    need("rules" in cartsvc and "rules" in ordersvc, "cart and orders services must import and use rules.py")
    need("with_for_update" in ordersvc or "FOR UPDATE" in ordersvc.upper(), "place order must lock the confirmation row (FOR UPDATE)")


# ----------------------------------------------------------------------------- runner
def selftest():
    D = Data(X.data_dir)
    P = build_picks(D)
    problems = []
    for a, d in P["allergen"].items():
        if not d:
            problems.append(f"no dish for allergen {a}")
    for k in ("veg", "egg", "nonveg", "jain", "veg_nonjain", "plain", "other", "pricey", "fast"):
        if not P[k]:
            problems.append(f"no pick {k}")
    if P["pricey"] and math.ceil(2001 / P["pricey"]["price"]) > 20:
        problems.append("pricey dish needs more than 20 units")
    print("picks:", {k: (v["id"] if isinstance(v, dict) and "id" in v else "...") for k, v in P.items() if k not in ("allergen", "closed")})
    print("allergen picks:", {a: d["id"] for a, d in P["allergen"].items() if d})
    print("fast dish:", P["fast"]["id"], "eta", D.eta(P["fast"], "Bengaluru"), "prep", P["fast"]["prep_minutes"])
    cases = [("Delhi", dict(cuisine={"chinese"})), ("Bengaluru", dict(min_rating=4.5)), ("Mumbai", dict(max_price=120)),
             ("Pune", dict(spice_min=4)), ("Chennai", dict(spice_max=1)), ("Hyderabad", dict(veg=True)),
             ("Delhi", dict(min_price=500)), ("Bengaluru", dict(cuisine={"south indian", "desserts"}, max_price=200, spice_min=1)),
             ("Bengaluru", dict(max_eta=45))]
    for city, f in cases:
        n = len(D.expected_ids(city, "nonveg", [], **f))
        print(f"  expected results {city} {list(f)}: {n}")
        if n == 0:
            problems.append(f"filter case {city} {f} has no results")
    for d in DIETS:
        if not D.expected_ids("Pune", d, []):
            problems.append(f"diet {d} has no results in Pune")
    for a in ALLERGENS:
        if not D.expected_ids("Mumbai", "nonveg", [a]):
            problems.append(f"allergen {a} leaves nothing in Mumbai")
    fe = D.eta(P["fast"], "Bengaluru")
    print("shortest ETA in Bengaluru:", fe, "minutes")
    print("SELFTEST", "FAIL" if problems else "OK", problems)
    return 1 if problems else 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:8010")
    ap.add_argument("--fast", default=None, help="second server with SIM_SPEED=fast and a short confirmation TTL")
    ap.add_argument("--fast-ttl", type=float, default=3)
    ap.add_argument("--fast-speed", type=float, default=300)
    ap.add_argument("--data", default=None)
    ap.add_argument("--repo", default=None)
    ap.add_argument("--only", default=None, help="run only checks whose id starts with this")
    ap.add_argument("--strict", action="store_true", help="treat SKIP as failure")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--out", default=str(Path(__file__).parent))
    a = ap.parse_args()

    X.base, X.fast, X.fast_ttl, X.fast_speed, X.repo = a.base, a.fast, a.fast_ttl, a.fast_speed, a.repo
    data_dir = a.data
    if not data_dir:
        root = Path(a.repo or ".")
        hit = next(iter(root.rglob("restaurants.json")), None)
        if not hit:
            print("cannot find restaurants.json, pass --data")
            return 2
        data_dir = str(hit.parent)
    X.data_dir = data_dir
    if a.selftest:
        return selftest()
    X.data = Data(data_dir)
    X.pick = build_picks(X.data)

    rows = []
    for cid, title, rules, needs, fn in CHECKS:
        if a.only and not cid.startswith(a.only):
            continue
        t0 = time.time()
        if (needs == "fast" and not X.fast) or (needs == "repo" and not X.repo):
            status, msg = "SKIP", f"needs --{needs}"
        else:
            try:
                fn()
                status, msg = "PASS", ""
            except Skip as e:
                status, msg = "SKIP", str(e)
            except AssertionError as e:
                status, msg = "FAIL", str(e)
            except Exception as e:  # network errors, bad JSON shape, KeyError ...
                status, msg = "FAIL", f"{type(e).__name__}: {e}"
        rows.append((cid, title, rules, status, msg, round(time.time() - t0, 2)))
        print(f"{status:5} {cid} {title}" + (f"\n        -> {msg}" if msg else ""))

    npass = sum(r[3] == "PASS" for r in rows)
    nfail = sum(r[3] == "FAIL" for r in rows)
    nskip = sum(r[3] == "SKIP" for r in rows)
    print(f"\nSUMMARY: {npass} passed, {nfail} failed, {nskip} skipped, {len(rows)} total")

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    commit = ""
    if a.repo:
        commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=a.repo, capture_output=True, text=True).stdout.strip()
    md = [f"# Phase 1 verification report", "", f"- Run at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", f"- Commit: `{commit or 'n/a'}`",
          f"- Result: **{npass} passed, {nfail} failed, {nskip} skipped** of {len(rows)} checks", "",
          "| Check | What it proves | RULES.md | Result |", "|---|---|---|---|"]
    for cid, title, rules, status, msg, secs in rows:
        md.append(f"| {cid} | {title} | {rules} | {status} |")
    (out / "REPORT.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    (out / "last_results.json").write_text(json.dumps([dict(id=r[0], title=r[1], rules=r[2], status=r[3], message=r[4]) for r in rows], indent=1), encoding="utf-8")
    bad = [r for r in rows if r[3] == "FAIL" or (a.strict and r[3] == "SKIP")]
    (out / "last_failures.txt").write_text("\n".join(f"{r[0]} {r[1]} (RULES {r[2]})\n   {r[4]}" for r in bad), encoding="utf-8")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
