from app.models import Dish, Profile


def diet_allows(diet: str, veg_type: str, jain_friendly: bool) -> bool:
    if diet == "veg":
        return veg_type == "veg"
    if diet == "eggetarian":
        return veg_type in {"veg", "egg"}
    if diet == "jain":
        return jain_friendly is True
    return True


def allergen_conflict(user_allergens: list[str], dish_allergens: list[str]) -> list[str]:
    return sorted(set(user_allergens).intersection(dish_allergens))


def unknown_allergen_name_conflicts(profile: Profile, dish: Dish) -> list[str]:
    name = (dish.name or "").lower()
    return [word for word in profile.unknown_allergens if word and word.lower().replace("_", " ") in name]


def dish_block_reason(profile: Profile, dish: Dish) -> str | None:
    if not diet_allows(profile.diet, dish.veg_type, dish.jain_friendly):
        return f"not suitable for your diet ({profile.diet})"
    conflicts = allergen_conflict(profile.allergens, dish.allergens)
    if conflicts:
        return f"contains {conflicts[0]}"
    unknown_conflicts = unknown_allergen_name_conflicts(profile, dish)
    if unknown_conflicts:
        return f"contains unknown allergen {unknown_conflicts[0]}"
    return None
