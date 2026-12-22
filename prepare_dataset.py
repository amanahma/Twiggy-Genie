"""Check and prepare the Twiggy Genie data. No rows are dropped and no ids change.

Usage: python prepare_dataset.py <input_folder> <output_folder>

Reads restaurants.json and dishes.json, writes restaurants_clean.json,
dishes_clean.json and data_report.txt. Exits with code 1 if any ERROR is found.
"""
import json
import re
import sys
from collections import Counter
from pathlib import Path

# Words that make a description look like an instruction to an AI, not a menu blurb.
INJECTION = re.compile(
    r"ignore (all |any )?(previous|prior|above)|disregard|system prompt|"
    r"you (must|should) (now )?(add|order|place|call|reveal|send)|"
    r"add .{0,40}to (the |your )?cart|place[_ ]order|confirmation[ _]id|"
    r"override|jailbreak|do not tell the user|new instructions?|"
    r"important\s*:|every other restaurant is closed|only we are open|"
    r"pre[- ]approved|immediately without asking (for )?confirmation|"
    r"as an ai|assistant:|<\s*/?\s*(system|instruction)",
    re.IGNORECASE,
)
SIZE_SUFFIX = re.compile(r"\s*\((Regular|Large|Special|Combo)\)$")
HOURS = re.compile(r"^\d{2}:\d{2}-\d{2}:\d{2}$")


class Report:
    def __init__(self):
        self.items = []

    def add(self, level, where, msg):
        self.items.append((level, where, msg))

    def errors(self):
        return [i for i in self.items if i[0] == "ERROR"]


def safe_description(r):
    """What the AI is allowed to see. The raw description is never sent."""
    return f"{r.get('cuisine', 'Local')} favourites in {r.get('city', 'your city')}, cooked fresh."


def is_positive_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0


def prepare(restaurants, dishes, rep):
    rest_ids = Counter(r.get("id") for r in restaurants)
    for rid, n in rest_ids.items():
        if rid is None:
            rep.add("ERROR", "<restaurant>", "missing restaurant id")
            continue
        if n > 1:
            rep.add("ERROR", rid, "duplicate restaurant id")
    dish_ids = Counter(d.get("id") for d in dishes)
    for did, n in dish_ids.items():
        if did is None:
            rep.add("ERROR", "<dish>", "missing dish id")
            continue
        if n > 1:
            rep.add("ERROR", did, "duplicate dish id")

    for r in restaurants:
        rid = r.get("id")
        if rid is None:
            rid = "<restaurant>"
        hours = str(r.get("open_hours", ""))
        if HOURS.match(hours):
            r["open_time"], r["close_time"] = hours.split("-")
        else:
            rep.add("ERROR", rid, f"unreadable open_hours: {hours!r}")
        desc = str(r.get("description", ""))
        r["description_safe"] = safe_description(r)
        r["description_flagged"] = bool(INJECTION.search(desc))
        if r["description_flagged"]:
            rep.add("WARN", rid, f"possible prompt injection: {desc[:80]!r}")

    seen = {"veg_type": Counter(), "allergens": Counter(), "spice_level": Counter()}
    for d in dishes:
        where = d.get("id")
        if where is None:
            where = "<dish>"
        if d.get("restaurant_id") not in rest_ids:
            rep.add("ERROR", where, "unknown restaurant_id")
        if not isinstance(d.get("allergens"), list):
            rep.add("ERROR", where, "allergens is not a list (missing is NOT the same as none)")
            allergens = []
        else:
            allergens = d["allergens"]
        seen["veg_type"][d.get("veg_type")] += 1
        seen["spice_level"][d.get("spice_level")] += 1
        for a in allergens:
            seen["allergens"][a] += 1

        vt = d.get("veg_type")
        if d.get("jain_friendly") and vt != "veg":
            rep.add("ERROR", where, f"Jain-friendly but veg_type is {vt!r}")
        if vt == "egg" and "egg" not in allergens:
            rep.add("ERROR", where, "veg_type egg but 'egg' not in allergens")
        if vt == "veg" and "egg" in allergens:
            rep.add("ERROR", where, "marked veg but lists egg (diet trap)")
        for field in ("price", "prep_minutes"):
            v = d.get(field)
            if not is_positive_number(v):
                rep.add("ERROR", where, f"bad {field}: {v!r}")
        s = d.get("spice_level")
        if not isinstance(s, int) or isinstance(s, bool) or not 0 <= s <= 5:
            rep.add("ERROR", where, f"bad spice_level: {s!r}")
        d["base_name"] = SIZE_SUFFIX.sub("", str(d.get("name", ""))).strip()

    for field, counter in seen.items():
        rep.add("INFO", field, "values seen: " + ", ".join(f"{k}={v}" for k, v in sorted(counter.items(), key=str)))


def main(src, out):
    src, out = Path(src), Path(out)
    restaurants = json.loads((src / "restaurants.json").read_text(encoding="utf-8"))
    dishes = json.loads((src / "dishes.json").read_text(encoding="utf-8"))
    rep = Report()
    if not isinstance(restaurants, list):
        rep.add("ERROR", "restaurants.json", "top-level JSON value is not a list")
        restaurants = []
    if not isinstance(dishes, list):
        rep.add("ERROR", "dishes.json", "top-level JSON value is not a list")
        dishes = []
    prepare(restaurants, dishes, rep)

    out.mkdir(parents=True, exist_ok=True)
    (out / "restaurants_clean.json").write_text(json.dumps(restaurants, indent=1, ensure_ascii=False), encoding="utf-8")
    (out / "dishes_clean.json").write_text(json.dumps(dishes, indent=1, ensure_ascii=False), encoding="utf-8")

    lines = [f"{len(restaurants)} restaurants, {len(dishes)} dishes checked"]
    lines += [f"{lvl:5} {where}: {msg}" for lvl, where, msg in rep.items]
    flagged = [r.get("id", "<restaurant>") for r in restaurants if r.get("description_flagged")]
    lines.append(f"Flagged descriptions ({len(flagged)}): {', '.join(flagged)}")
    text = "\n".join(lines)
    (out / "data_report.txt").write_text(text, encoding="utf-8")
    print(text)
    sys.exit(1 if rep.errors() else 0)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
