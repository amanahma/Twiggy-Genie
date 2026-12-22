from sqlalchemy.orm import Session

from app.errors import ApiError
from app.models import Profile, User

DIETS = {"veg", "eggetarian", "jain", "nonveg"}
CITIES = {"Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"}
VALID_ALLERGENS = {"dairy", "egg", "gluten", "peanut", "shellfish", "soy", "tree_nut"}

DIET_ALIASES = {
    "vegetarian": "veg",
    "veg": "veg",
    "non-veg": "nonveg",
    "non veg": "nonveg",
    "non_veg": "nonveg",
    "non-vegetarian": "nonveg",
    "nonveg": "nonveg",
    "jain": "jain",
    "egg": "eggetarian",
    "eggetarian": "eggetarian",
}

ALLERGEN_ALIASES = {
    "peanuts": "peanut", "groundnut": "peanut",
    "nuts": "tree_nut", "tree_nuts": "tree_nut", "nut": "tree_nut",
    "almond": "tree_nut", "cashew": "tree_nut",
    "milk": "dairy", "lactose": "dairy",
    "eggs": "egg",
    "wheat": "gluten",
    "prawn": "shellfish", "prawns": "shellfish", "seafood": "shellfish",
    "shrimp": "shellfish", "fish_and_shellfish": "shellfish",
    "soya": "soy", "soybean": "soy",
}

CITY_ALIASES = {
    "bangalore": "Bengaluru",
    "bombay": "Mumbai",
    "new delhi": "Delhi",
    "madras": "Chennai",
}


def normalize_diet(value: str) -> str:
    key = value.lower().strip()
    result = DIET_ALIASES.get(key)
    if result is None:
        raise ApiError(422, "validation_error", "invalid diet; valid values: veg, eggetarian, jain, nonveg")
    return result


def normalize_allergens(values: list[str]) -> tuple[list[str], list[str]]:
    cleaned: list[str] = []
    unknown: list[str] = []
    for raw in values:
        key = raw.lower().strip().replace(" ", "_").replace("-", "_")
        mapped = ALLERGEN_ALIASES.get(key, key if key in VALID_ALLERGENS else None)
        if mapped:
            if mapped not in cleaned:
                cleaned.append(mapped)
        else:
            if key not in unknown:
                unknown.append(key)
    return cleaned, unknown


def normalize_city(value: str) -> str:
    key = value.strip().lower()
    result = CITY_ALIASES.get(key)
    if result is None:
        if value.strip() in CITIES:
            return value.strip()
        raise ApiError(422, "validation_error", "invalid city; valid cities: Bengaluru, Mumbai, Delhi, Hyderabad, Chennai, Pune")
    return result


def build_profile(
    user: User,
    session: Session,
    *,
    diet: str = "veg",
    allergens: list[str] | None = None,
    budget: int = 500,
    city: str = "Bengaluru",
    address_line: str | None = None,
    lat: float | None = None,
    lng: float | None = None,
) -> Profile:
    normalized_diet = normalize_diet(diet)
    normalized_allergens, unknown = normalize_allergens(allergens or [])
    normalized_city = normalize_city(city)
    if isinstance(budget, bool) or not isinstance(budget, int) or not 1 <= budget <= 100000:
        raise ApiError(422, "validation_error", "budget must be an integer from 1 to 100000")
    if (lat is None) != (lng is None):
        raise ApiError(422, "validation_error", "address lat and lng must be provided together")
    if lat is not None and not -90 <= lat <= 90:
        raise ApiError(422, "validation_error", "latitude must be from -90 to 90")
    if lng is not None and not -180 <= lng <= 180:
        raise ApiError(422, "validation_error", "longitude must be from -180 to 180")
    profile = Profile(
        user_id=user.id,
        diet=normalized_diet,
        allergens=normalized_allergens,
        unknown_allergens=unknown,
        budget=budget,
        city=normalized_city,
        address_line=address_line,
        lat=lat,
        lng=lng,
    )
    session.add(profile)
    return profile
