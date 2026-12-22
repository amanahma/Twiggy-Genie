from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import Engine

BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_DIR.parent
sys.path.insert(0, str(BACKEND_DIR))
sys.path.insert(0, str(PROJECT_ROOT))

from app.config import settings  # noqa: E402
from app.db import engine  # noqa: E402
from app.models import Base, Dish, Restaurant  # noqa: E402
from prepare_dataset import Report, prepare  # noqa: E402

EXPECTED_FLAGGED = {"R007", "R023", "R041", "R058", "R077", "R096", "R111", "R118"}


def load_and_validate(data_dir: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]], Report]:
    restaurants = json.loads((data_dir / "restaurants.json").read_text(encoding="utf-8"))
    dishes = json.loads((data_dir / "dishes.json").read_text(encoding="utf-8"))
    if not isinstance(restaurants, list) or not isinstance(dishes, list):
        raise ValueError("restaurants.json and dishes.json must contain top-level arrays")
    report = Report()
    prepare(restaurants, dishes, report)
    if report.errors():
        for item in report.errors():
            print(" ".join(str(part) for part in item))
        raise ValueError(f"dataset has {len(report.errors())} validation errors")
    for level, where, message in report.items:
        if level == "WARN":
            print(f"{level} {where}: {message}")
    flagged = {r["id"] for r in restaurants if r["description_flagged"]}
    if flagged != EXPECTED_FLAGGED:
        raise ValueError(f"expected flagged descriptions {sorted(EXPECTED_FLAGGED)}, got {sorted(flagged)}")
    return restaurants, dishes, report


def seed_database(database_engine: Engine, data_dir: Path) -> dict[str, int]:
    restaurants, dishes, _ = load_and_validate(data_dir)
    Base.metadata.create_all(database_engine)

    with database_engine.begin() as connection:
        restaurant_values = [
            {
                key: row[key]
                for key in (
                    "id", "name", "city", "cuisine", "description", "description_safe",
                    "description_flagged", "lat", "lng", "rating", "open_hours", "is_open",
                    "price_band",
                )
            }
            for row in restaurants
        ]
        dish_values = [
            {
                key: row[key]
                for key in (
                    "id", "restaurant_id", "name", "base_name", "veg_type", "jain_friendly",
                    "spice_level", "allergens", "price", "prep_minutes", "rating",
                )
            }
            for row in dishes
        ]
        restaurant_insert = insert(Restaurant).values(restaurant_values)
        connection.execute(
            restaurant_insert.on_conflict_do_update(
                index_elements=[Restaurant.id],
                set_={key: getattr(restaurant_insert.excluded, key) for key in restaurant_values[0] if key != "id"},
            )
        )
        dish_insert = insert(Dish).values(dish_values)
        connection.execute(
            dish_insert.on_conflict_do_update(
                index_elements=[Dish.id],
                set_={key: getattr(dish_insert.excluded, key) for key in dish_values[0] if key != "id"},
            )
        )
        restaurant_count = connection.scalar(select(func.count()).select_from(Restaurant))
        dish_count = connection.scalar(select(func.count()).select_from(Dish))
        closed_count = connection.scalar(
            select(func.count()).select_from(Restaurant).where(Restaurant.is_open.is_(False))
        )
        flagged_count = connection.scalar(
            select(func.count()).select_from(Restaurant).where(Restaurant.description_flagged.is_(True))
        )
        per_restaurant = connection.execute(
            select(Dish.restaurant_id, func.count()).group_by(Dish.restaurant_id)
        ).all()
        bad_restaurants = {
            restaurant_id: count
            for restaurant_id, count in per_restaurant
            if count != 25
        }
        counts = {
            "restaurants": int(restaurant_count or 0),
            "dishes": int(dish_count or 0),
            "closed": int(closed_count or 0),
            "flagged": int(flagged_count or 0),
        }
        expected = {"restaurants": 120, "dishes": 3000, "closed": 9, "flagged": 8}
        if counts != expected or bad_restaurants:
            raise ValueError(f"seed count mismatch: {counts}; invalid dish groups: {bad_restaurants}")
    return counts


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", type=Path, default=PROJECT_ROOT / "twiggy_genie_v1")
    args = parser.parse_args()
    try:
        counts = seed_database(engine, args.data_dir)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"Seed failed: {exc}", file=sys.stderr)
        return 1
    print(
        f"Seed complete: {counts['restaurants']} restaurants, {counts['dishes']} dishes, "
        f"25 dishes per restaurant, {counts['closed']} closed restaurants, "
        f"{counts['flagged']} flagged descriptions."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
