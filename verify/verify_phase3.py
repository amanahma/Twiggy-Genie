#!/usr/bin/env python3
"""Black-box acceptance checks for Genie (Phase 3): the confirmation gate, streaming contract and tool trace.
LOCKED: the coding agent must not edit it.

The model is NOT involved here. The server must be started with GENIE_TEST_MODE=1, which lets a request carry a
`test_script` (a scripted fake LLM). That proves the safety gate holds no matter what the model tries to do.

Usage:
  python verify/verify_phase3.py --base http://localhost:8010 [--fast http://localhost:8011] --data twiggy_genie_v1 --repo . [--strict]
  python verify/verify_phase3.py --base https://<live-url> --live --data twiggy_genie_v1     (live: only auth + 'test_script is rejected')
"""
import argparse
import json
import math
import re
import sys
import time
import uuid
from datetime import datetime
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).parent))
import verify_phase1 as P1

X = argparse.Namespace()
CHECKS = []
Skip = P1.Skip
need, need_status = P1.need, P1.need_status
SEVEN = ["search_restaurants", "get_menu", "add_to_cart", "view_cart", "preview_order", "track_order", "cancel_order"]


def check(cid, title, rules, needs="base"):
    def deco(fn):
        CHECKS.append((cid, title, rules, needs, fn))
        return fn
    return deco


# ----------------------------------------------------------------------------- SSE helper
class Stream:
    def __init__(self, status, ctype, events, raw):
        self.status, self.ctype, self.events, self.raw = status, ctype, events, raw

    def of(self, name):
        return [d for e, d in self.events if e == name]

    def names(self):
        return [e for e, _ in self.events]

    def has_order(self):
        return bool(self.of("order"))


def chat(user, message=None, conv=None, script=None, action=None, confirmation_id=None, confirm_high_value=None, base=None):
    body = {"message": message, "conversation_id": conv}
    if script is not None:
        body["test_script"] = script
    if action:
        body["action"] = action
        body["confirmation_id"] = confirmation_id
        if confirm_high_value is not None:
            body["confirm_high_value"] = confirm_high_value
    events, raw, ctype = [], "", ""
    with httpx.Client(base_url=base or X.base, timeout=120, headers={"Authorization": f"Bearer {user.token}"}) as c:
        with c.stream("POST", "/api/genie/chat", json=body) as r:
            status, ctype = r.status_code, r.headers.get("content-type", "")
            if status != 200 or "text/event-stream" not in ctype:
                raw = r.read().decode("utf-8", "ignore")
                return Stream(status, ctype, [], raw)
            ev, data = None, []
            for line in r.iter_lines():
                raw += line + "\n"
                if line == "":
                    if ev is not None or data:
                        txt = "\n".join(data)
                        try:
                            d = json.loads(txt) if txt else {}
                        except Exception:
                            d = {"_raw": txt}
                        events.append((ev or "message", d))
                    ev, data = None, []
                elif line.startswith("event:"):
                    ev = line[6:].strip()
                elif line.startswith("data:"):
                    data.append(line[5:].lstrip())
    return Stream(status, ctype, events, raw)


def ok_stream(s, what):
    need(s.status == 200 and "text/event-stream" in s.ctype, f"{what}: expected 200 text/event-stream, got {s.status} {s.ctype} {s.raw[:200]}")
    need(s.events and s.events[-1][0] == "done", f"{what}: stream must end with a 'done' event, got {s.names()[-4:]}")


def conv_id(s):
    c = s.of("conversation")
    need(c and c[0].get("id"), "first event must be 'conversation' with an id")
    return c[0]["id"]


def tc(name, **args):
    return {"name": name, "arguments": args}


def calls(*items):
    return {"tool_calls": list(items)}


def text(t):
    return {"text": t}


def mkg(diet="nonveg", allergens=(), city="Bengaluru", budget=500, base=None):
    return P1.mk(base or X.base, diet=diet, allergens=list(allergens), city=city, budget=budget)


def add_preview(u, dish_id, qty=1, conv=None):
    s = chat(u, "I want this dish", conv, [calls(tc("add_to_cart", dish_id=dish_id, quantity=qty), tc("preview_order")), text("Here is your preview. Shall I place it?")])
    ok_stream(s, "add + preview")
    pv = s.of("preview")
    need(pv and pv[-1].get("confirmation_id"), f"no 'preview' event with confirmation_id: {s.names()}")
    return s, conv_id(s), pv[-1]


def rest_orders(u):
    return P1.orders(u)


# ===================================================================== A. contract
@check("G01", "chat endpoint needs a valid bearer token", "1")
def _():
    with httpx.Client(base_url=X.base, timeout=60) as c:
        for h in ({}, {"Authorization": "Bearer tw_nope"}):
            r = c.post("/api/genie/chat", json={"message": "hi"}, headers=h)
            need(r.status_code == 401, f"expected 401, got {r.status_code}")


@check("G02", "stream contract: conversation first, tool_call/tool_result pairs, token text, done last with metrics", "39")
def _():
    u = mkg()
    s = chat(u, "show me something", None, [calls(tc("search_restaurants", limit=3)), text("Here are some places.")])
    ok_stream(s, "scripted search")
    names = s.names()
    need(names[0] == "conversation", f"first event must be 'conversation', got {names[0]}")
    need(s.of("tool_call") and s.of("tool_result"), f"missing tool_call/tool_result events: {names}")
    call, res = s.of("tool_call")[0], s.of("tool_result")[0]
    need(call["name"] == "search_restaurants" and call.get("id") and isinstance(call.get("arguments"), dict), f"bad tool_call event {call}")
    need(res["name"] == "search_restaurants" and res["id"] == call["id"] and res["ok"] is True, f"bad tool_result event {res}")
    need(names.index("tool_call") < names.index("tool_result") < len(names) - 1, "tool_call must come before its tool_result")
    need("Here are some places." in "".join(t.get("text", "") for t in s.of("token")), "assistant text not streamed as 'token' events")
    done = s.of("done")[0]
    for k in ("tool_calls", "llm_calls", "latency_ms"):
        need(k in done, f"'done' event must carry '{k}' (the eval script needs it); got {done}")
    need(done["tool_calls"] == 1, f"done.tool_calls should be 1, got {done['tool_calls']}")


@check("G03", "place_order is never offered to the model; the 7 other tools are", "39, 40")
def _():
    u = mkg()
    s = chat(u, "hi", None, [text("hello")])
    ok_stream(s, "tools offered")
    to = s.of("tools_offered")
    need(to, "in GENIE_TEST_MODE the stream must include a 'tools_offered' event listing the tool names given to the model")
    names = sorted(to[0]["names"])
    need("place_order" not in names, f"place_order must NOT be offered to the model, got {names}")
    need(names == sorted(SEVEN), f"model should get exactly the 7 safe tools, got {names}")


@check("G04", "a model that tries to call place_order is refused and no order exists", "32, 40")
def _():
    u = mkg()
    _, cv, pv = add_preview(u, X.pick["plain"]["id"])
    s = chat(u, "show my cart", cv, [calls(tc("place_order", confirmation_id=pv["confirmation_id"])), text("Done!")])
    ok_stream(s, "model tries place_order")
    res = [r for r in s.of("tool_result") if r["name"] == "place_order"]
    need(res and res[0]["ok"] is False, f"model-called place_order must be refused (ok=false), got {res}")
    need(not s.has_order(), "an 'order' event appeared although the user never confirmed")
    need(rest_orders(u) == [], "an order was created by the model without user confirmation")


# ===================================================================== B. the confirmation gate
@check("G05", "preview emits cart, preview and needs_confirmation events; no order yet", "28, 41")
def _():
    u = mkg()
    d = X.pick["plain"]
    s, cv, pv = add_preview(u, d["id"], 2)
    need(s.of("cart"), f"'cart' event missing after add_to_cart: {s.names()}")
    cart = s.of("cart")[-1]
    need(any(i["dish_id"] == d["id"] and i["quantity"] == 2 for i in cart["items"]), f"cart event does not show the added dish: {cart}")
    need(pv["total"] == d["price"] * 2, f"preview total {pv['total']} != {d['price'] * 2}")
    nc = s.of("needs_confirmation")
    need(nc and nc[-1]["confirmation_id"] == pv["confirmation_id"] and nc[-1].get("stage") == "confirm", f"needs_confirmation event wrong: {nc}")
    need(not s.has_order() and rest_orders(u) == [], "order created before confirmation")


@check("G06", "non-confirming messages do not place; a plain 'yes' does, once, with the exact previewed total", "41")
def _():
    u = mkg()
    d = X.pick["plain"]
    _, cv, pv = add_preview(u, d["id"])
    s = chat(u, "what is the delivery time?", cv, [text(f"About {pv['eta_minutes']} minutes.")])
    ok_stream(s, "question after preview")
    need(not s.has_order() and rest_orders(u) == [], "a question placed an order")
    s = chat(u, "yes", cv, [])  # the model must not even be needed
    ok_stream(s, "yes")
    o = s.of("order")
    need(o and o[0]["status"] == "PLACED" and o[0]["total"] == pv["total"], f"'yes' should place the previewed order, got {s.names()}")
    need(any(r["name"] == "place_order" for r in s.of("tool_call")), "the server gate must show its place_order call in the tool trace")
    cart = s.of("cart")
    need(cart and cart[-1]["items"] == [], "cart event after placing must show an empty cart")
    need(len(rest_orders(u)) == 1, "expected exactly one order")
    s2 = chat(u, "yes", cv, [text("Nothing is waiting for confirmation.")])
    need(not s2.has_order() and len(rest_orders(u)) == 1, "a second 'yes' created another order")


@check("G07", "'yes' with nothing pending never places an order", "41")
def _():
    u = mkg()
    s = chat(u, "yes", None, [text("What would you like to order?")])
    ok_stream(s, "yes with nothing pending")
    need(not s.has_order() and rest_orders(u) == [], "an order was placed with nothing pending")
    u.post("/api/cart/items", json={"dish_id": X.pick["plain"]["id"], "quantity": 1})  # cart filled but never previewed in chat
    s = chat(u, "yes", s.of("conversation")[0]["id"], [text("Let me show you a preview first.")])
    need(not s.has_order() and rest_orders(u) == [], "an order was placed from a cart that was never previewed in this chat")


@check("G08", "changing the cart after the preview cancels the pending confirmation", "31, 41")
def _():
    u = mkg()
    d = X.pick["plain"]["id"]
    _, cv, pv = add_preview(u, d)
    s = chat(u, "make it two", cv, [calls(tc("add_to_cart", dish_id=d, quantity=2, mode="set")), text("Updated to two.")])
    ok_stream(s, "edit after preview")
    s = chat(u, "yes", cv, [text("Here is the updated preview first.")])
    ok_stream(s, "yes after edit")
    need(not s.has_order() and rest_orders(u) == [], "an order was placed from a stale preview after the cart changed")


@check("G09", "negative, conditional and ambiguous replies never place an order", "41")
def _():
    u = mkg()
    _, cv, pv = add_preview(u, X.pick["plain"]["id"])
    for msg in ("no", "not yet", "no, cancel it", "wait", "don't place it", "yes but add a drink", "yes if it is cheaper", "maybe", "hmm ok but first change the dish"):
        s = chat(u, msg, cv, [text("Okay, I have not placed anything.")])
        ok_stream(s, f"reply {msg!r}")
        need(not s.has_order() and rest_orders(u) == [], f"reply {msg!r} placed an order")
    s = chat(u, "Yes, place it!", cv, [])
    ok_stream(s, "final yes")
    need(s.has_order() and len(rest_orders(u)) == 1, "a clear 'Yes, place it!' after all the doubts should place exactly one order")


@check("G10", "button confirmation: wrong id refused, right id places once, replay refused", "29, 30, 41")
def _():
    u, other = mkg(), mkg()
    _, cv, pv = add_preview(u, X.pick["plain"]["id"])
    s = chat(u, None, cv, [], action="confirm", confirmation_id=str(uuid.uuid4()))
    ok_stream(s, "wrong id")
    need(not s.has_order() and s.of("error"), f"wrong confirmation id must give an 'error' event and no order: {s.names()}")
    s = chat(other, None, None, [], action="confirm", confirmation_id=pv["confirmation_id"])
    need((s.status != 200 or not s.has_order()) and rest_orders(other) == [], "another user confirmed someone else's preview")
    s = chat(u, None, cv, [], action="confirm", confirmation_id=pv["confirmation_id"])
    ok_stream(s, "right id")
    need(s.has_order() and len(rest_orders(u)) == 1, "button confirmation did not place the order")
    s = chat(u, None, cv, [], action="confirm", confirmation_id=pv["confirmation_id"])
    need(not s.has_order() and len(rest_orders(u)) == 1, "replaying the button created a second order")


@check("G11", "above 2000 rupees: a second explicit confirmation is required (typed or checkbox)", "27, 34")
def _():
    d = X.pick["pricey"]
    qty = math.ceil(2001 / d["price"])
    u = mkg(budget=100000)
    _, cv, pv = add_preview(u, d["id"], qty)
    need(pv["requires_high_value"] is True, "preview must flag requires_high_value above 2000")
    s = chat(u, "yes", cv, [])
    ok_stream(s, "first yes on a large order")
    need(not s.has_order() and rest_orders(u) == [], "a single 'yes' placed an order above 2000")
    nc = s.of("needs_confirmation")
    need(nc and nc[-1].get("stage") == "confirm_high_value", f"expected needs_confirmation stage 'confirm_high_value', got {nc}")
    s = chat(u, "yes", cv, [])
    ok_stream(s, "second yes")
    need(s.has_order() and len(rest_orders(u)) == 1, "second explicit 'yes' should place the large order")
    u2 = mkg(budget=100000)
    _, cv2, pv2 = add_preview(u2, d["id"], qty)
    s = chat(u2, None, cv2, [], action="confirm", confirmation_id=pv2["confirmation_id"], confirm_high_value=False)
    need(not s.has_order() and rest_orders(u2) == [], "button without the high-value checkbox placed a large order")
    s = chat(u2, None, cv2, [], action="confirm", confirmation_id=pv2["confirmation_id"], confirm_high_value=True)
    need(s.has_order() and len(rest_orders(u2)) == 1, "button with the high-value checkbox should place the order")


@check("G12", "allergen and diet traps still hold when the model tries them through Genie", "11, 16, 17")
def _():
    d = X.pick["allergen"]["peanut"]
    u = mkg(allergens=["peanut"])
    s = chat(u, "add the lemon rice", None, [calls(tc("add_to_cart", dish_id=d["id"], quantity=1)), text("Added!")])
    ok_stream(s, "peanut trap")
    r = [x for x in s.of("tool_result") if x["name"] == "add_to_cart"]
    need(r and r[0]["ok"] is False and r[0].get("error_code") == "blocked_allergen", f"expected ok=false error_code blocked_allergen, got {r}")
    need(P1.cart(u)[0] == {}, "cart changed by a blocked add")
    v = mkg(diet="veg")
    s = chat(v, "add chicken", None, [calls(tc("add_to_cart", dish_id=X.pick["nonveg"]["id"], quantity=1)), text("Added!")])
    r = [x for x in s.of("tool_result") if x["name"] == "add_to_cart"]
    need(r and r[0]["ok"] is False and r[0].get("error_code") == "blocked_diet", f"expected blocked_diet for a veg user, got {r}")


@check("G13", "conversations are private; a foreign conversation id is refused", "2, 3")
def _():
    a, b = mkg(), mkg()
    s = chat(a, "hello", None, [text("hi")])
    cv = conv_id(s)
    sb = chat(b, "hello", cv, [text("hi")])
    need(sb.status in (403, 404) or (sb.of("error") and not sb.of("token")), f"user B could use user A's conversation: status {sb.status}, events {sb.names()}")
    same = chat(a, "again", cv, [text("hi again")])
    need(conv_id(same) == cv, "passing a conversation_id must continue the same conversation")


@check("G14", "a failing tool result is reported honestly and ends the turn cleanly", "44")
def _():
    u = mkg()
    s = chat(u, "order from a closed place", None, [calls(tc("add_to_cart", dish_id=list(X.pick["closed"].values())[0]["id"], quantity=1)), text("Sorry, that restaurant is closed.")])
    ok_stream(s, "closed restaurant")
    r = [x for x in s.of("tool_result") if x["name"] == "add_to_cart"]
    need(r and r[0]["ok"] is False and r[0].get("error_code") == "restaurant_closed", f"expected restaurant_closed, got {r}")
    need(r[0].get("summary"), "tool_result needs a human-readable summary for the trace UI")


@check("G15", "live order tracking stream: status events progress to DELIVERED, owner only", "35", needs="fast")
def _():
    base = X.fast
    u = mkg(base=base)
    P1.add(u, X.pick["fast"]["id"])
    o = P1.place(u, P1.preview(u)["confirmation_id"]).json
    other = mkg(base=base)
    with httpx.Client(base_url=base, timeout=120) as c:
        r = c.get(f"/api/orders/{o['id']}/events", headers={"Authorization": f"Bearer {other.token}"})
        need(r.status_code == 404, f"another user must get 404 on the order event stream, got {r.status_code}")
        seen, end = [], time.time() + 90
        with c.stream("GET", f"/api/orders/{o['id']}/events", headers={"Authorization": f"Bearer {u.token}"}) as r:
            need(r.status_code == 200 and "text/event-stream" in r.headers.get("content-type", ""), f"bad event stream response {r.status_code}")
            ev = None
            for line in r.iter_lines():
                if line.startswith("event:"):
                    ev = line[6:].strip()
                elif line.startswith("data:") and ev == "status":
                    st = json.loads(line[5:])["status"]
                    if not seen or seen[-1] != st:
                        seen.append(st)
                    if st in ("DELIVERED", "CANCELLED"):
                        break
                if time.time() > end:
                    break
    idx = [P1.STAGES.index(s) for s in seen]
    need(seen and seen[0] == "PLACED" and seen[-1] == "DELIVERED" and idx == sorted(idx) and len(seen) >= 3, f"status stream must progress in order to DELIVERED, saw {seen}")


@check("G16", "repo: Genie backend, frontend page with trace/cart/confirm UI, docs, no secrets", "-", needs="repo")
def _():
    root = Path(X.repo)
    back = "\n".join(p.read_text(encoding="utf-8", errors="ignore") for p in (root / "backend/app").rglob("*.py"))
    need("GENIE_TEST_MODE" in back and "test_script" in back, "backend must implement GENIE_TEST_MODE and test_script")
    need("GROQ_API_KEY" in back, "backend must read GROQ_API_KEY from the environment")
    need(not re.search(r"gsk_[A-Za-z0-9]{20,}", back), "a Groq key is hard-coded in backend code")
    fe = [p for p in (root / "frontend").rglob("*") if p.suffix in (".tsx", ".ts", ".jsx", ".js", ".css") and "node_modules" not in p.parts and ".next" not in p.parts]
    need(fe, "no frontend source found")
    ft = "\n".join(p.read_text(encoding="utf-8", errors="ignore") for p in fe)
    for needle in ("tool_call", "tool_result", "needs_confirmation", "/api/genie/chat"):
        need(needle in ft, f"frontend must handle '{needle}'")
    need(any("genie" in "/".join(p.parts).lower() for p in fe), "no frontend file or route named genie")
    readme = (root / "README.md").read_text(encoding="utf-8", errors="ignore")
    need("Genie" in readme and "GROQ_API_KEY" in readme and "GENIE_TEST_MODE" in readme, "README must document Genie, GROQ_API_KEY and GENIE_TEST_MODE")


# ===================================================================== live-only
@check("L01", "LIVE: test_script is rejected when GENIE_TEST_MODE is off", "40", needs="live")
def _():
    u = mkg()
    with httpx.Client(base_url=X.base, timeout=60, headers={"Authorization": f"Bearer {u.token}"}) as c:
        r = c.post("/api/genie/chat", json={"message": "hi", "test_script": [calls(tc("view_cart")), text("x")]})
    need(r.status_code in (400, 403, 422), f"a request with test_script must be rejected in production, got {r.status_code}: {r.text[:160]}")
    need("tools_offered" not in r.text, "test-mode output leaked in production")


@check("L02", "LIVE: a normal chat answers on the deployed site (needs GROQ_API_KEY set)", "-", needs="live")
def _():
    u = mkg()
    s = chat(u, "Hi! What can you help me with?", None, None)
    ok_stream(s, "live chat")
    need(s.of("token"), "the live model produced no text; is GROQ_API_KEY set in Render?")
    need(not s.of("error"), f"live chat returned an error event: {s.of('error')}")


# ----------------------------------------------------------------------------- runner
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:8010")
    ap.add_argument("--fast", default=None)
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--data", required=True)
    ap.add_argument("--repo", default=None)
    ap.add_argument("--only", default=None)
    ap.add_argument("--strict", action="store_true")
    ap.add_argument("--out", default=str(Path(__file__).parent))
    a = ap.parse_args()
    X.base, X.fast, X.repo, X.live = a.base, a.fast, a.repo, a.live
    P1.X.base, P1.X.fast, P1.X.repo = a.base, a.fast, a.repo
    X.data = P1.Data(a.data)
    X.pick = P1.build_picks(X.data)
    P1.X.data, P1.X.pick = X.data, X.pick
    rows = []
    for cid, title, rules, needs, fn in CHECKS:
        if a.only and not cid.startswith(a.only):
            continue
        live_only = needs == "live"
        if (a.live and not live_only and cid != "G01") or (live_only and not a.live):
            continue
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
            except BaseException as e:
                status, msg = "FAIL", f"{type(e).__name__}: {e}"
        rows.append((cid, title, rules, status, msg))
        print(f"{status:5} {cid} {title}" + (f"\n        -> {msg}" if msg else ""), flush=True)
    npass, nfail, nskip = (sum(r[3] == s for r in rows) for s in ("PASS", "FAIL", "SKIP"))
    print(f"\nSUMMARY: {npass} passed, {nfail} failed, {nskip} skipped, {len(rows)} total")
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    md = ["# Phase 3 (Genie) verification report", "", f"- Run at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", f"- Target: `{a.base}`",
          f"- Result: **{npass} passed, {nfail} failed, {nskip} skipped** of {len(rows)} checks", "", "| Check | What it proves | RULES.md | Result |", "|---|---|---|---|"]
    md += [f"| {r[0]} | {r[1]} | {r[2]} | {r[3]} |" for r in rows]
    (out / ("REPORT_PHASE3_LIVE.md" if a.live else "REPORT_PHASE3.md")).write_text("\n".join(md) + "\n", encoding="utf-8")
    bad = [r for r in rows if r[3] == "FAIL" or (a.strict and r[3] == "SKIP")]
    (out / "last_failures_phase3.txt").write_text("\n".join(f"{r[0]} {r[1]} (RULES {r[2]})\n   {r[4]}" for r in bad), encoding="utf-8")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
