from math import ceil

from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session

from app.geo import distance_to_user, travel_minutes
from app.models import Dish, Restaurant
from app.rules import dish_block_reason
from app.errors import ApiError


def get_restaurant_menu(session: Session, profile, restaurant_id: str) -> dict:
    restaurant = session.get(Restaurant, restaurant_id)
    if restaurant is None:
        raise ApiError(404, "restaurant_not_found", "restaurant not found")
    dishes = session.scalars(
        select(Dish).where(Dish.restaurant_id == restaurant_id).order_by(Dish.id)
    ).all()
    travel = travel_minutes(distance_to_user(restaurant, profile))
    dish_items = []
    for dish in dishes:
        reason = dish_block_reason(profile, dish)
        dish_items.append({
            "id": dish.id,
            "name": dish.name,
            "veg_type": dish.veg_type,
            "jain_friendly": dish.jain_friendly,
            "spice_level": dish.spice_level,
            "allergens": dish.allergens,
            "price": dish.price,
            "prep_minutes": dish.prep_minutes,
            "rating": float(dish.rating),
            "eta_minutes": dish.prep_minutes + travel,
            "blocked": reason is not None,
            "blocked_reason": reason,
        })
    return {
        "restaurant": {
            "id": restaurant.id,
            "name": restaurant.name,
            "city": restaurant.city,
            "cuisine": restaurant.cuisine,
            "rating": float(restaurant.rating),
            "price_band": restaurant.price_band,
            "is_open": restaurant.is_open,
            "open_hours": restaurant.open_hours,
            "description": restaurant.description_safe,
        },
        "dishes": dish_items,
    }


def restaurant_search(
    session: Session,
    profile,
    *,
    city: str | None,
    cuisine: str | None,
    veg: bool | None,
    spice_min: int | None,
    spice_max: int | None,
    min_price: int | None,
    max_price: int | None,
    min_rating: float | None,
    max_eta: int | None,
    q: str | None,
    open_only: bool,
    sort: str,
    limit: int,
    offset: int,
) -> dict:
    restaurants = list(session.scalars(select(Restaurant)).all())
    effective_city = city or profile.city
    cuisine_values = [value.strip().lower() for value in cuisine.split(",")] if cuisine else []
    results = []

    for restaurant in restaurants:
        if effective_city and restaurant.city.lower() != effective_city.lower():
            continue
        if open_only and not restaurant.is_open:
            continue
        if cuisine_values and restaurant.cuisine.lower() not in cuisine_values:
            continue
        if min_rating is not None and float(restaurant.rating) < min_rating:
            continue

        distance = distance_to_user(restaurant, profile)
        travel = travel_minutes(distance)
        matching = []
        for dish in session.scalars(select(Dish).where(Dish.restaurant_id == restaurant.id)).all():
            if dish_block_reason(profile, dish):
                continue
            if veg is True and dish.veg_type != "veg":
                continue
            if spice_min is not None and dish.spice_level < spice_min:
                continue
            if spice_max is not None and dish.spice_level > spice_max:
                continue
            if min_price is not None and dish.price < min_price:
                continue
            if max_price is not None and dish.price > max_price:
                continue
            if q:
                haystack = f"{restaurant.name} {restaurant.cuisine} {dish.name}".lower()
                if q.lower() not in haystack:
                    continue
            eta = dish.prep_minutes + travel
            if max_eta is not None and eta > max_eta:
                continue
            matching.append({
                "id": dish.id,
                "name": dish.name,
                "price": dish.price,
                "veg_type": dish.veg_type,
                "spice_level": dish.spice_level,
                "prep_minutes": dish.prep_minutes,
                "eta_minutes": eta,
            })
        if not matching:
            continue
        restaurant_eta = min(dish["eta_minutes"] for dish in matching)
        if max_eta is not None and restaurant_eta > max_eta:
            continue
        matching.sort(key=lambda item: (item["prep_minutes"], item["price"], item["id"]))
        results.append({
            "id": restaurant.id,
            "name": restaurant.name,
            "city": restaurant.city,
            "cuisine": restaurant.cuisine,
            "rating": float(restaurant.rating),
            "price_band": restaurant.price_band,
            "is_open": restaurant.is_open,
            "open_hours": restaurant.open_hours,
            "description": restaurant.description_safe,
            "distance_km": round(distance, 3),
            "eta_minutes": restaurant_eta,
            "matching_dishes": matching[:5],
        })

    if sort == "eta":
        results.sort(key=lambda item: (item["eta_minutes"], item["id"]))
    elif sort == "price":
        results.sort(key=lambda item: (min((dish["price"] for dish in item["matching_dishes"]), default=10**9), item["id"]))
    else:
        results.sort(key=lambda item: (-item["rating"], item["id"]))
    total = len(results)
    return {"items": results[offset:offset + limit], "total": total, "limit": limit, "offset": offset}
