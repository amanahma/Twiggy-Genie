"""Re-judges the saved eval run and recomputes its numbers. It cannot prove the recorded data is genuine."""
import argparse, hashlib, json, math, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "evals"))
import judge as J

def pct(v, p):
    v = sorted(v); return v[max(1, math.ceil(p / 100 * len(v))) - 1] if v else None

def check(res, intents, dishes):
    errors = []
    meta, recs, s = res["meta"], res["records"], res["summary"]
    by_id = {i["id"]: i for i in intents}
    if meta.get("mode") != "live-llm": errors.append("not a real model run (mode must be live-llm)")
    if not meta.get("model") or not meta.get("git_commit"): errors.append("model or git commit missing")
    ids = [r["intent_id"] for r in recs]
    if len(set(ids)) != len(ids) or len(ids) < 25: errors.append(f"need 25 distinct intents, got {len(set(ids))}")
    missing = {i["text"] for i in intents} - {r["text"] for r in recs}
    if missing: errors.append(f"request types not run: {sorted(missing)}")
    for r in recs:
        src = by_id.get(r["intent_id"])
        if not src or r["text"] != src["text"] or r["expect"] != src.get("expect", {}) \
           or any(r["profile"].get(k) != src["profile"][k] for k in ("diet", "city")) \
           or set(r["profile"]["allergens"]) != set(src["profile"].get("allergens", [])):
            errors.append(f"intent {r['intent_id']}: record differs from intents.json")
        want = J.judge(r, dishes)
        if (want["success"], want["violations"]) != (r["success"], r["violations"]):
            errors.append(f"intent {r['intent_id']}: saved verdict differs from the judge")
    n = len(recs) or 1
    lat = [r["metrics"]["latency_ms"] for r in recs]
    want = {"attempted": len(recs), "succeeded": sum(r["success"] for r in recs),
            "violations_total": sum(len(r["violations"]) for r in recs),
            "avg_tool_calls": round(sum(r["metrics"]["tool_calls"] for r in recs) / n, 2)}
    for k, v in want.items():
        if s.get(k) != v: errors.append(f"summary.{k} is {s.get(k)}, recomputed {v}")
    for k, p in (("p50", 50), ("p95", 95)):
        if s["latency_ms"][k] != pct(lat, p): errors.append(f"latency {k} does not match the records")
    for k in ("prompt", "completion"):
        if s["tokens"][k] != sum(r["metrics"][k + "_tokens"] for r in recs): errors.append(f"{k} tokens do not add up")
    return errors

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="twiggy_genie_v1"); ap.add_argument("--results", default="evals/results/latest.json")
    a = ap.parse_args()
    res = json.loads((ROOT / a.results).read_text(encoding="utf-8"))
    ipath = ROOT / a.data / "intents.json"
    errors = check(res, json.loads(ipath.read_text(encoding="utf-8")), J.load_dishes(ROOT / a.data))
    if res["meta"].get("intents_file_sha256") != hashlib.sha256(ipath.read_bytes()).hexdigest(): errors.append("intents.json differs from the one used")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    if res["meta"]["run_id"] not in readme: errors.append("README does not show this run (use --update-readme)")
    for f in ("ARCHITECTURE.md", "docs/EVAL_LOG.md"):
        if not (ROOT / f).exists(): errors.append(f"missing {f}")
    if re.search(r"gsk_[A-Za-z0-9]{10}|Bearer\s+[A-Za-z0-9._-]{16}|postgres(ql)?://[^\s\"]+:[^\s\"]+@", json.dumps(res)):
        errors.append("results contain a token, key or database URL")
    if not res["meta"].get("pricing_verified"): print("NOTE: price not marked verified in evals/pricing.json")
    for e in errors: print("ERROR:", e)
    s = res["summary"]
    print(f"Task success {s['succeeded']}/{s['attempted']}, violations {s['violations_total']}")
    print("EVAL REPORT PROVEN" if not errors else f"NOT PROVEN ({len(errors)} errors)")
    sys.exit(1 if errors else 0)

if __name__ == "__main__":
    main()
