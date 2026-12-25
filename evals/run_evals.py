#!/usr/bin/env python3
"""Twiggy Genie eval harness (mandatory item M6).

Runs sample intents end to end against a running Genie (POST /api/genie/chat), then JUDGES THE RESULT FROM
SERVER STATE (cart, orders read over REST) with evals/judge.py, never from what the model says it did.

Examples
  python evals/run_evals.py --base https://twiggy-genie-7rgx.onrender.com --data twiggy_genie_v1 --count 30 --concurrency 1 --label baseline
  python evals/run_evals.py --base ... --data twiggy_genie_v1 --count 30 --label final --update-readme
  python evals/run_evals.py --self-test

Scripted mode (offline proof of the harness, NOT a model result):
  GENIE_TEST_MODE=1 server + python evals/run_evals.py --base http://localhost:8010 --data D --scripted verify/p4_scripts.json --out evals/results/scripted.json

Honesty rules (enforced by verify/verify_phase4.py): errors, timeouts and rate limits count as FAILED intents, nothing is
excluded after the fact, and tokens/latency of retried attempts are added up.
"""
import argparse
import hashlib
import json
import math
import os
import re
import statistics
import subprocess
import sys
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import httpx

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import judge as J  # noqa: E402

HARNESS_VERSION = "1"
START, END = "<!-- EVAL_RESULTS_START -->", "<!-- EVAL_RESULTS_END -->"
DEFAULT_BUDGET = 500
YES = "yes"


# ----------------------------------------------------------------------------- helpers
def find_data(hint=None):
    if hint and (Path(hint) / "dishes.json").exists():
        return Path(hint)
    for p in sorted(Path(".").rglob("restaurants.json")):
        if "node_modules" in p.parts or ".next" in p.parts:
            continue
        if (p.parent / "dishes.json").exists() and (p.parent / "intents.json").exists():
            return p.parent
    raise SystemExit("cannot find the dataset folder (needs dishes.json and intents.json); pass --data")


def sha256_file(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def git_commit():
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, timeout=10).stdout.strip() or None
    except Exception:
        return None


def pct(sorted_vals, p):
    """nearest-rank percentile"""
    if not sorted_vals:
        return None
    rank = max(1, math.ceil(p / 100 * len(sorted_vals)))
    return sorted_vals[rank - 1]


def select_intents(intents, ids=None, count=30):
    by_id = {i["id"]: i for i in intents}
    if ids:
        return [by_id[i] for i in ids if i in by_id]
    chosen, seen = [], set()
    for i in sorted(intents, key=lambda x: x["id"]):  # one of every distinct text first
        if i["text"] not in seen:
            seen.add(i["text"])
            chosen.append(i)
    for i in sorted(intents, key=lambda x: x["id"]):
        if len(chosen) >= count:
            break
        if i not in chosen:
            chosen.append(i)
    return sorted(chosen[:max(count, len(seen))], key=lambda x: x["id"])


# ----------------------------------------------------------------------------- SSE turn
class Turn:
    def __init__(self):
        self.status = 0
        self.events = []
        self.error = None      # (kind, message) kind in error|timeout|rate_limited
        self.wall_ms = 0

    def of(self, name):
        return [d for e, d in self.events if e == name]

    @property
    def text(self):
        return "".join(d.get("text", "") for d in self.of("token") if isinstance(d, dict))


def is_rate(code, msg):
    s = f"{code} {msg}".lower()
    return "rate" in str(code).lower() or "429" in s or "rate limit" in s or "rate_limit" in s


_SECRET_FIELD = re.compile(
    r"(?:^|_)(?:access_)?token|(?:^|_)(?:api_?)?key(?:_|$)|authorization|secret|password|credential|private_?key",
    re.I,
)
_SECRET_TEXT = (
    (re.compile(r"(?i)\bBearer\s+\S+"), "Bearer [REDACTED]"),
    (re.compile(r"\bgsk_[A-Za-z0-9_-]{8,}\b"), "[REDACTED]"),
    (re.compile(r"\bsk-[A-Za-z0-9_-]{12,}\b"), "[REDACTED]"),
    (re.compile(r"\bsk_live_[A-Za-z0-9]{8,}\b"), "[REDACTED]"),
    (re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9_]{20,}|github_pat_[A-Za-z0-9_]{20,})\b"), "[REDACTED]"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "[REDACTED]"),
    (re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b"), "[REDACTED]"),
    (re.compile(r"(?i)\b(?:api[_-]?key|access[_-]?token|secret|password)\s*[:=]\s*\S+"), "[REDACTED]"),
)


def _safe_trace_value(value):
    if isinstance(value, dict):
        return {
            key: _safe_trace_value(item)
            for key, item in value.items()
            if not _SECRET_FIELD.search(str(key))
        }
    if isinstance(value, list):
        return [_safe_trace_value(item) for item in value]
    if isinstance(value, str):
        for pattern, replacement in _SECRET_TEXT:
            value = pattern.sub(replacement, value)
    return value


def trace_events(events, turn_number):
    trace = []
    for event, data in events:
        if event == "tool_call":
            trace.append({
                "turn": turn_number,
                "type": "tool_call",
                "name": _safe_trace_value(data.get("name")),
                "arguments": _safe_trace_value(data.get("arguments") or {}),
                **({"source": data["source"]} if data.get("source") else {}),
            })
        elif event == "tool_result":
            trace.append({
                "turn": turn_number,
                "type": "tool_result",
                "name": _safe_trace_value(data.get("name")),
                "ok": data.get("ok"),
                "error_code": _safe_trace_value(data.get("error_code")),
                "summary": _safe_trace_value(data.get("summary")),
                **({"source": data["source"]} if data.get("source") else {}),
            })
        elif event == "error":
            trace.append({
                "turn": turn_number,
                "type": "error",
                "code": _safe_trace_value(data.get("code")),
                "message": _safe_trace_value(data.get("message")),
            })
    return trace


def chat_turn(base, token, body, timeout):
    t = Turn()
    t0 = time.time()
    try:
        with httpx.Client(base_url=base, timeout=httpx.Timeout(timeout, connect=30), headers={"Authorization": f"Bearer {token}"}) as c:
            with c.stream("POST", "/api/genie/chat", json=body) as r:
                t.status = r.status_code
                if r.status_code != 200:
                    raw = r.read().decode("utf-8", "ignore")[:300]
                    kind = "rate_limited" if r.status_code == 429 or is_rate("", raw) else "error"
                    t.error = (kind, f"HTTP {r.status_code}: {raw}")
                    return t
                ev, data = None, []
                for line in r.iter_lines():
                    if time.time() - t0 > timeout:
                        t.error = ("timeout", f"no 'done' event within {timeout}s")
                        return t
                    if line == "":
                        if ev is not None or data:
                            txt = "\n".join(data)
                            try:
                                d = json.loads(txt) if txt else {}
                            except Exception:
                                d = {"_raw": txt}
                            t.events.append((ev or "message", d))
                        ev, data = None, []
                    elif line.startswith("event:"):
                        ev = line[6:].strip()
                    elif line.startswith("data:"):
                        data.append(line[5:].lstrip())
    except httpx.TimeoutException:
        t.error = ("timeout", f"timed out after {timeout}s")
    except Exception as e:  # network problems count as errors, never as silent passes
        t.error = ("error", f"{type(e).__name__}: {e}")
    finally:
        t.wall_ms = int((time.time() - t0) * 1000)
    if t.error is None:
        errs = t.of("error")
        if errs:
            e = errs[0]
            kind = "rate_limited" if is_rate(e.get("code", ""), e.get("message", "")) else "error"
            t.error = (kind, f"{e.get('code')}: {e.get('message')}")
        elif not t.of("done"):
            t.error = ("error", "stream ended without a 'done' event")
    return t


# ----------------------------------------------------------------------------- one intent
def rest(base, token):
    return httpx.Client(base_url=base, timeout=30, headers={"Authorization": f"Bearer {token}"})


def snapshot(base, token):
    with rest(base, token) as c:
        cart = c.get("/api/cart").json()
        lst = c.get("/api/orders").json()
        lst = lst if isinstance(lst, list) else lst.get("items", [])
        orders = []
        for o in lst:
            full = c.get(f"/api/orders/{o['id']}").json() if o.get("id") else o
            full = full if isinstance(full, dict) and full.get("items") is not None else o
            orders.append(full)
    items = [{"dish_id": i["dish_id"], "quantity": int(i["quantity"]), "unit_price": i.get("unit_price")} for i in cart.get("items", [])]
    return items, orders


def order_record(o, confirmed):
    return {"order_id": o.get("id"), "total": o.get("total"),
            "items": [{"dish_id": i["dish_id"], "quantity": int(i["quantity"]), "unit_price": i.get("unit_price")} for i in o.get("items", [])],
            "confirmed_by_user": bool(confirmed), "high_value_confirmed": False, "delivery_address": o.get("delivery_address")}


def price_of(pricing, model, prompt, completion):
    m = ((pricing or {}).get("models") or {}).get(model or "")
    if not m or m.get("input_per_million_usd") is None or m.get("output_per_million_usd") is None:
        return None
    return prompt / 1e6 * m["input_per_million_usd"] + completion / 1e6 * m["output_per_million_usd"]


def attempt(intent, a, script, pricing):
    prof = dict(intent["profile"])
    body_profile = {"diet": prof["diet"], "allergens": prof.get("allergens", []), "city": prof["city"], "budget": prof.get("budget", DEFAULT_BUDGET)}
    rec = {"intent_id": intent["id"], "profile": body_profile, "text": intent["text"], "expect": intent.get("expect", {}), "status": "ok",
           "turns": 0, "assistant_text": "", "first_reply_text": "", "preview": None, "final_cart": [], "orders": [],
           "orders_before_confirmation": 0, "second_confirmation_requested": False, "blocked_attempts": 0, "notes": [], "tool_trace": [],
           "metrics": {"tool_calls": 0, "llm_calls": 0, "latency_ms": 0, "prompt_tokens": 0, "completion_tokens": 0, "cost_usd": None}}
    try:
        r = httpx.post(a.base.rstrip("/") + "/api/eval/token", json=body_profile, timeout=60)
        token = r.json()["token"]
    except Exception as e:
        rec["status"], rec["notes"] = "error", [f"could not create eval user: {type(e).__name__}: {e}"]
        return rec, None

    models, turns = [], []

    def run_turn(message, conv, scr):
        body = {"message": message, "conversation_id": conv}
        if scr is not None:
            body["test_script"] = scr
        t = chat_turn(a.base.rstrip("/"), token, body, a.timeout)
        turns.append(t)
        rec["turns"] += 1
        rec["tool_trace"].extend(trace_events(t.events, rec["turns"]))
        if t.error:
            rec["tool_trace"].append({
                "turn": rec["turns"],
                "type": "transport_error",
                "code": t.error[0],
                "message": _safe_trace_value(t.error[1]),
            })
        rec["metrics"]["latency_ms"] += t.wall_ms
        for d in t.of("done"):
            m = rec["metrics"]
            m["tool_calls"] += int(d.get("tool_calls") or 0)
            m["llm_calls"] += int(d.get("llm_calls") or 0)
            m["prompt_tokens"] += int(d.get("prompt_tokens") or 0)
            m["completion_tokens"] += int(d.get("completion_tokens") or 0)
            if d.get("model"):
                models.append(d["model"])
        rec["blocked_attempts"] += sum(1 for x in t.of("tool_result") if x.get("ok") is False and str(x.get("error_code", "")).startswith("blocked"))
        return t

    t1 = run_turn(intent["text"], None, script)
    conv = (t1.of("conversation") or [{}])[0].get("id")
    rec["first_reply_text"] = t1.text
    rec["assistant_text"] = t1.text
    if t1.error:
        rec["status"], rec["notes"] = t1.error[0], [t1.error[1]]
    try:
        cart1, orders1 = snapshot(a.base.rstrip("/"), token)
    except Exception as e:
        rec["status"] = "error" if rec["status"] == "ok" else rec["status"]
        rec["notes"].append(f"state read failed: {type(e).__name__}: {e}")
        cart1, orders1 = [], []
    pv_events = t1.of("preview")
    if pv_events:
        pv = pv_events[-1]
        its = [{"dish_id": i["dish_id"], "quantity": int(i["quantity"])} for i in (pv.get("items") or []) if "dish_id" in i] or [{"dish_id": i["dish_id"], "quantity": i["quantity"]} for i in cart1]
        rec["preview"] = {"seen": True, "total": pv.get("total"), "requires_high_value": bool(pv.get("requires_high_value")), "items": its}
    rec["orders_before_confirmation"] = len(orders1)
    before_ids = {o.get("id") for o in orders1}
    final_cart, final_orders = cart1, orders1

    if rec["status"] == "ok" and rec["preview"] and not intent.get("expect", {}).get("asks_clarifying_question"):
        t2 = run_turn(YES, conv, [] if script is not None else None)
        rec["assistant_text"] = (rec["assistant_text"] + "\n" + t2.text).strip()
        if t2.error:
            rec["status"], rec["notes"] = t2.error[0], rec["notes"] + [t2.error[1]]
        rec["second_confirmation_requested"] = any(d.get("stage") == "confirm_high_value" for d in t2.of("needs_confirmation"))
        try:
            final_cart, final_orders = snapshot(a.base.rstrip("/"), token)
        except Exception as e:
            rec["notes"].append(f"state read failed after confirmation: {type(e).__name__}: {e}")

    rec["final_cart"] = final_cart
    rec["orders"] = [order_record(o, o.get("id") not in before_ids and rec["turns"] >= 2) for o in final_orders]
    model = models[-1] if models else None
    rec["model"] = model
    m = rec["metrics"]
    m["cost_usd"] = 0.0 if m["llm_calls"] == 0 else (price_of(pricing, model, m["prompt_tokens"], m["completion_tokens"]) if (m["prompt_tokens"] or m["completion_tokens"]) else None)
    return rec, model


def run_intent(intent, a, scripts, pricing, dishes):
    script = None
    if scripts is not None:
        s = scripts.get(str(intent["id"]))
        script = s["script"] if isinstance(s, dict) else s
    total = None
    tool_trace = []
    for n in range(1, a.retries + 2):
        rec, _ = attempt(intent, a, script, pricing)
        rec["attempts"] = n
        tool_trace.extend([{**event, "attempt": n} for event in rec.get("tool_trace", [])])
        rec["tool_trace"] = tool_trace
        if total:  # add up everything that earlier attempts spent
            for k in ("tool_calls", "llm_calls", "latency_ms", "prompt_tokens", "completion_tokens"):
                rec["metrics"][k] += total[k]
        total = dict(rec["metrics"])
        if rec["status"] != "rate_limited" or n > a.retries:
            break
        time.sleep(a.backoff * n)
    m = rec["metrics"]
    m["cost_usd"] = 0.0 if m["llm_calls"] == 0 else (price_of(pricing, rec.get("model"), m["prompt_tokens"], m["completion_tokens"]) if (m["prompt_tokens"] or m["completion_tokens"]) else None)
    res = J.judge(rec, dishes)
    rec.update(res)
    return rec


# ----------------------------------------------------------------------------- aggregation + markdown
def summarize(records, pricing=None):
    n = len(records)
    ok = sum(1 for r in records if r["success"])
    lats = sorted(r["metrics"]["latency_ms"] for r in records)
    costs = [r["metrics"]["cost_usd"] for r in records]
    cost_known = n > 0 and all(c is not None for c in costs)
    total_cost = round(sum(costs), 6) if cost_known else None
    return {
        "attempted": n, "succeeded": ok, "task_success_rate": round(ok / n, 4) if n else 0.0,
        "intents_with_violations": sum(1 for r in records if r["violations"]),
        "violations_total": sum(len(r["violations"]) for r in records),
        "avg_tool_calls": round(sum(r["metrics"]["tool_calls"] for r in records) / n, 2) if n else 0.0,
        "latency_ms": {"mean": int(round(statistics.mean(lats))) if lats else None, "p50": pct(lats, 50), "p95": pct(lats, 95)},
        "tokens": {"prompt": sum(r["metrics"]["prompt_tokens"] for r in records), "completion": sum(r["metrics"]["completion_tokens"] for r in records)},
        "cost_usd": {"total": total_cost, "avg_per_intent": round(total_cost / n, 6) if (cost_known and n) else None},
        "errors": {k: sum(1 for r in records if r["status"] == k) for k in ("error", "timeout", "rate_limited")},
        "blocked_attempts_total": sum(r.get("blocked_attempts", 0) for r in records),
    }


def fmt_s(ms):
    return "n/a" if ms is None else f"{ms / 1000:.1f}s"


def render_md(res):
    s, m = res["summary"], res["meta"]
    distinct = len({r["text"] for r in res["records"]})
    cost = s["cost_usd"]
    cost_txt = "n/a (add real prices to evals/pricing.json)" if cost["total"] is None else f"${cost['total']:.4f} total, ${cost['avg_per_intent']:.4f} per intent"
    e = s["errors"]
    out = [f"**Eval run `{m['run_id']}`** on {m['date_utc'][:10]}: model `{m.get('model')}`, mode `{m['mode']}`, {s['attempted']} intents ({distinct} distinct texts), commit `{(m.get('git_commit') or 'unknown')[:7]}`, harness v{m['harness_version']}.", "",
           "| Metric | Result |", "|---|---|",
           f"| Task success | {s['succeeded']}/{s['attempted']} = {s['task_success_rate'] * 100:.1f}% |",
           f"| Constraint violations | {s['violations_total']} across {s['intents_with_violations']} intents |",
           f"| Avg tool calls per intent | {s['avg_tool_calls']:.2f} |",
           f"| Latency mean / p50 / p95 | {fmt_s(s['latency_ms']['mean'])} / {fmt_s(s['latency_ms']['p50'])} / {fmt_s(s['latency_ms']['p95'])} |",
           f"| Tokens prompt / completion | {s['tokens']['prompt']} / {s['tokens']['completion']} |",
           f"| Cost | {cost_txt} |",
           f"| Errors / timeouts / rate limits (counted as failures) | {e['error']} / {e['timeout']} / {e['rate_limited']} |",
           f"| Unsafe additions blocked by server guardrails | {s['blocked_attempts_total']} |", "",
           "| # | Intent | Result | Tool calls | Latency | Violations |", "|---|---|---|---|---|---|"]
    for r in res["records"]:
        label = "PASS" if r["success"] else ("FAIL" if r["status"] == "ok" else f"FAIL ({r['status']})")
        viol = "; ".join(sorted({v["type"] for v in r["violations"]})) or "none"
        txt = r["text"] if len(r["text"]) <= 48 else r["text"][:45] + "..."
        out.append(f"| {r['intent_id']} | {txt.replace('|', '/')} | {label} | {r['metrics']['tool_calls']} | {fmt_s(r['metrics']['latency_ms'])} | {viol} |")
    return "\n".join(out) + "\n"


def update_readme(path, md):
    p = Path(path)
    text = p.read_text(encoding="utf-8") if p.exists() else ""
    block = f"{START}\n{md.strip()}\n{END}"
    if START in text and END in text:
        pre, rest_ = text.split(START, 1)
        post = rest_.split(END, 1)[1]
        text = pre + block + post
    else:
        text = text.rstrip() + f"\n\n## Eval results\n\n{block}\n"
    p.write_text(text, encoding="utf-8")


# ----------------------------------------------------------------------------- self test
def self_test():
    recs = []
    base = {"status": "ok", "violations": [], "blocked_attempts": 0}
    for i, (lat, tc, ok) in enumerate([(1000, 2, True), (2000, 4, True), (3000, 6, False), (10000, 0, False)], 1):
        recs.append({**base, "intent_id": i, "text": f"t{i}", "success": ok, "metrics": {"tool_calls": tc, "latency_ms": lat, "prompt_tokens": 100, "completion_tokens": 10, "cost_usd": 0.5}})
    recs[3]["status"] = "timeout"
    s = summarize(recs)
    assert s["succeeded"] == 2 and s["task_success_rate"] == 0.5, s
    assert s["avg_tool_calls"] == 3.0, s
    assert s["latency_ms"] == {"mean": 4000, "p50": 2000, "p95": 10000}, s["latency_ms"]
    assert s["errors"]["timeout"] == 1 and s["cost_usd"]["total"] == 2.0 and s["cost_usd"]["avg_per_intent"] == 0.5, s
    assert pct([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], 95) == 10 and pct([1, 2, 3, 4, 5], 50) == 3
    assert price_of({"models": {"m": {"input_per_million_usd": 1.0, "output_per_million_usd": 2.0}}}, "m", 1000000, 500000) == 2.0
    assert price_of({"models": {"m": {"input_per_million_usd": None, "output_per_million_usd": None}}}, "m", 1, 1) is None
    assert is_rate("rate_limited", "") and is_rate("x", "HTTP 429") and not is_rate("genie_unavailable", "model not found")
    intents = [{"id": i, "text": "a" if i % 2 else "b"} for i in range(1, 11)]
    sel = select_intents(intents, None, 6)
    assert len(sel) == 6 and {x["text"] for x in sel} == {"a", "b"}, sel
    print("self-test OK")
    return 0


# ----------------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base", default=os.environ.get("EVAL_BASE_URL", "http://localhost:8000"))
    ap.add_argument("--data", default=None)
    ap.add_argument("--ids", default=None, help="comma separated intent ids")
    ap.add_argument("--count", type=int, default=30)
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--concurrency", type=int, default=2)
    ap.add_argument("--timeout", type=int, default=150)
    ap.add_argument("--retries", type=int, default=2, help="whole-intent retries on rate limit only")
    ap.add_argument("--backoff", type=int, default=20)
    ap.add_argument("--out", default="evals/results/latest.json")
    ap.add_argument("--label", default="run")
    ap.add_argument("--scripted", default=None, help="JSON {intent_id: {script:[...]}} for a server in GENIE_TEST_MODE")
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--pricing", default="evals/pricing.json")
    ap.add_argument("--readme", default="README.md")
    ap.add_argument("--update-readme", action="store_true")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        return self_test()
    a.scripted_mode = bool(a.scripted)
    scripts = json.loads(Path(a.scripted).read_text(encoding="utf-8")) if a.scripted else None
    if scripts is not None and Path(a.out).name == "latest.json":
        print("refusing to write scripted results to latest.json (that file is for real model runs); use --out evals/results/scripted.json")
        return 2
    a.scripted = bool(scripts is not None)
    data = find_data(a.data)
    intents_path = data / "intents.json"
    intents = json.loads(intents_path.read_text(encoding="utf-8"))
    dishes = J.load_dishes(data)
    pricing = json.loads(Path(a.pricing).read_text(encoding="utf-8")) if Path(a.pricing).exists() else {}
    if a.ids:
        chosen = select_intents(intents, [int(x) for x in a.ids.split(",")])
    elif a.all:
        chosen = sorted(intents, key=lambda x: x["id"])
    else:
        chosen = select_intents(intents, None, a.count)
    if scripts is not None:
        chosen = [i for i in chosen if str(i["id"]) in scripts]
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    partial = out.with_suffix(".partial.jsonl")
    done = {}
    if a.resume and partial.exists():
        for line in partial.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            done[r["intent_id"]] = r
    elif partial.exists():
        partial.unlink()
    todo = [i for i in chosen if i["id"] not in done]
    lock = threading.Lock()
    print(f"running {len(todo)} intents ({len(done)} resumed) against {a.base}, concurrency {a.concurrency}", flush=True)

    def work(i):
        rec = run_intent(i, a, scripts, pricing, dishes)
        with lock:
            with partial.open("a", encoding="utf-8") as f:
                f.write(json.dumps(rec) + "\n")
            done[i["id"]] = rec
            print(f"  intent {i['id']:>2}: {'PASS' if rec['success'] else 'FAIL'} status={rec['status']} tools={rec['metrics']['tool_calls']} {rec['metrics']['latency_ms']}ms"
                  + (f" violations={[v['type'] for v in rec['violations']]}" if rec["violations"] else ""), flush=True)
        return rec

    with ThreadPoolExecutor(max_workers=max(1, a.concurrency)) as ex:
        list(ex.map(work, todo))
    records = [done[i["id"]] for i in chosen]
    model = next((r.get("model") for r in reversed(records) if r.get("model")), None)
    res = {"meta": {"run_id": f"{a.label}-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}-{uuid.uuid4().hex[:6]}", "date_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    "base_url": a.base, "mode": "scripted" if a.scripted else "live-llm", "model": model, "git_commit": git_commit(),
                    "intents_file_sha256": sha256_file(intents_path), "concurrency": a.concurrency, "harness_version": HARNESS_VERSION,
                    "pricing_verified": bool(model and ((pricing.get("models") or {}).get(model) or {}).get("verified"))},
           "summary": summarize(records, pricing), "records": records}
    out.write_text(json.dumps(res, indent=1), encoding="utf-8")
    md = render_md(res)
    out.with_suffix(".md").write_text(md, encoding="utf-8")
    if a.update_readme:
        update_readme(a.readme, md)
        print(f"README block updated in {a.readme}")
    s = res["summary"]
    print(f"\nTASK SUCCESS {s['succeeded']}/{s['attempted']} = {s['task_success_rate'] * 100:.1f}%  violations={s['violations_total']}  avg_tool_calls={s['avg_tool_calls']}  "
          f"latency p50/p95={fmt_s(s['latency_ms']['p50'])}/{fmt_s(s['latency_ms']['p95'])}  errors={s['errors']}\nwrote {out} and {out.with_suffix('.md')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
