from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_session
from app.errors import ApiError
from app.geo import distance_to_user, travel_minutes
from app.models import Dish, Restaurant
from app.rules import dish_block_reason
from app.security import current_user
from app.services.catalog import restaurant_search

router = APIRouter(prefix="/api/restaurants", tags=["catalog"])


@router.get("")
def search_restaurants(
    city: str | None = None,
    cuisine: str | None = None,
    veg: bool | None = None,
    spice_min: int | None = Query(default=None, ge=0, le=5),
    spice_max: int | None = Query(default=None, ge=0, le=5),
    min_price: int | None = Query(default=None, ge=0),
    max_price: int | None = Query(default=None, ge=0),
    min_rating: float | None = Query(default=None, ge=0, le=5),
    max_eta: int | None = Query(default=None, ge=0),
    q: str | None = None,
    open_only: bool = True,
    sort: str = Query(default="rating", pattern="^(rating|eta|price)$"),
    limit: int = Query(default=20, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
    auth=Depends(current_user),
    session: Session = Depends(get_session),
):
    _, profile, _ = auth
    return restaurant_search(
        session, profile, city=city, cuisine=cuisine, veg=veg,
        spice_min=spice_min, spice_max=spice_max, min_price=min_price,
        max_price=max_price, min_rating=min_rating, max_eta=max_eta, q=q,
        open_only=open_only, sort=sort, limit=limit, offset=offset,
    )


@router.get("/{restaurant_id}/menu")
def get_menu(restaurant_id: str, auth=Depends(current_user), session: Session = Depends(get_session)):
    _, profile, _ = auth
    restaurant = session.get(Restaurant, restaurant_id)
    if restaurant is None:
        raise ApiError(404, "restaurant_not_found", "restaurant not found")
    dishes = session.scalars(select(Dish).where(Dish.restaurant_id == restaurant_id).order_by(Dish.id)).all()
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
