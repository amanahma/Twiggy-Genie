import hashlib
import json
import uuid
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import rules
from app.clock import now
from app.config import settings
from app.errors import ApiError
from app.geo import DEFAULT_CITY_POINTS, distance_to_user, travel_minutes
from app.models import Cart, CartItem, Confirmation, Dish, Order, OrderItem, Restaurant
from app.services.cart import cart_items, get_or_create_cart


def rerun_order_rules(session: Session, cart: Cart, profile) -> tuple[list[tuple[Dish, object]], Restaurant]:
    """Re-check every order rule in the order service using the current profile."""
    items = cart_items(session, cart)
    if not items:
        raise ApiError(409, "cart_empty", "cart is empty")
    restaurant = session.get(Restaurant, cart.restaurant_id)
    if restaurant is None:
        raise ApiError(404, "restaurant_not_found", "restaurant not found")
    if not restaurant.is_open:
        raise ApiError(409, "restaurant_closed", "restaurant is closed")
    for dish, item in items:
        if isinstance(item.quantity, bool) or not isinstance(item.quantity, int) or not 1 <= item.quantity <= 20:
            raise ApiError(422, "bad_quantity", "quantity must be a whole number from 1 to 20")
        reason = rules.dish_block_reason(profile, dish)
        if reason and reason.startswith("not suitable"):
            raise ApiError(422, "blocked_diet", f"blocked: {reason}")
        if reason:
            raise ApiError(422, "blocked_allergen", f"blocked: {reason}")
    return items, restaurant


def fingerprint(user_id, restaurant_id: str, items: list[tuple[Dish, object]], total: int) -> str:
    payload = {
        "user_id": str(user_id),
        "restaurant_id": restaurant_id,
        "items": [
            [dish.id, item.quantity, dish.price]
            for dish, item in sorted(items, key=lambda pair: pair[0].id)
        ],
        "total": total,
    }
    return hashlib.sha256(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode()).hexdigest()


def create_preview(session: Session, user, profile) -> dict:
    cart = get_or_create_cart(session, user.id)
    items, restaurant = rerun_order_rules(session, cart, profile)
    total = sum(dish.price * item.quantity for dish, item in items)
    prep = max(dish.prep_minutes for dish, _ in items)
    travel = travel_minutes(distance_to_user(restaurant, profile))
    eta = prep + travel
    requires_high_value = total > 2000
    timestamp = now()
    confirmation = Confirmation(
        id=uuid.uuid4(),
        user_id=user.id,
        restaurant_id=restaurant.id,
        fingerprint=fingerprint(user.id, restaurant.id, items, total),
        total=total,
        eta_minutes=eta,
        requires_high_value=requires_high_value,
        created_at=timestamp,
        expires_at=timestamp + timedelta(seconds=settings.confirmation_ttl_seconds),
    )
    session.add(confirmation)
    session.flush()
    warnings = []
    if total > profile.budget:
        warnings.append(f"Cart total is above your budget of ₹{profile.budget}.")
    if requires_high_value:
        warnings.append("This order is above ₹2,000 and needs a second confirmation.")
    preview_items = [
        {
            "dish_id": dish.id,
            "name": dish.name,
            "unit_price": dish.price,
            "quantity": item.quantity,
            "line_total": dish.price * item.quantity,
        }
        for dish, item in sorted(items, key=lambda pair: pair[0].id)
    ]
    session.commit()
    return {
        "confirmation_id": str(confirmation.id),
        "restaurant": restaurant.id,
        "items": preview_items,
        "total": total,
        "eta_minutes": eta,
        "over_budget": total > profile.budget,
        "budget": profile.budget,
        "requires_high_value": requires_high_value,
        "expires_at": confirmation.expires_at.isoformat(),
        "warnings": warnings,
    }


def compute_status(
    placed_at,
    now_value,
    prep_minutes: int,
    eta_minutes: int,
    cancelled_at,
    speed: float = 1.0,
) -> str:
    if cancelled_at is not None:
        return "CANCELLED"
    elapsed_real_minutes = (now_value - placed_at).total_seconds() / 60
    e = elapsed_real_minutes * speed
    if e < 1:
        return "PLACED"
    if e < 3:
        return "ACCEPTED"
    if e < 3 + prep_minutes:
        return "PREPARING"
    if e < eta_minutes:
        return "OUT_FOR_DELIVERY"
    return "DELIVERED"


def timeline(order: Order, prep_minutes: int, eta_minutes: int) -> list[dict]:
    stages = [
        ("Placed", 0),
        ("Accepted", 1),
        ("Preparing", 3),
        ("Out for delivery", 3 + prep_minutes),
        ("Delivered", eta_minutes),
    ]
    status = compute_status(order.placed_at, now(), prep_minutes, eta_minutes, order.cancelled_at, settings.sim_speed)
    status_index = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"].index(status) if status in {"PLACED","ACCEPTED","PREPARING","OUT_FOR_DELIVERY","DELIVERED"} else 4
    return [
        {"stage": name, "minutes": minutes, "reached": status == "CANCELLED" or index <= status_index}
        for index, (name, minutes) in enumerate(stages)
    ]


def order_response(session: Session, order: Order) -> dict:
    status = compute_status(order.placed_at, now(), order.prep_minutes, order.eta_minutes, order.cancelled_at, settings.sim_speed)
    restaurant = session.get(Restaurant, order.restaurant_id)
    items = session.scalars(select(OrderItem).where(OrderItem.order_id == order.id).order_by(OrderItem.dish_id)).all()
    e = ((now() - order.placed_at).total_seconds() / 60) * settings.sim_speed
    remaining = max(0, int(order.eta_minutes - e))
    estimated = order.placed_at + timedelta(minutes=order.eta_minutes)
    return {
        "id": str(order.id),
        "status": status,
        "restaurant": restaurant.name if restaurant else order.restaurant_id,
        "items": [
            {"dish_id": item.dish_id, "name": item.name, "unit_price": item.unit_price, "quantity": item.quantity,
             "line_total": item.unit_price * item.quantity}
            for item in items
        ],
        "total": order.total,
        "eta_minutes": order.eta_minutes,
        "placed_at": order.placed_at.isoformat(),
        "estimated_delivery_at": estimated.isoformat(),
        "minutes_remaining": remaining,
        "timeline": timeline(order, order.prep_minutes, order.eta_minutes),
        "can_cancel": status in {"PLACED", "ACCEPTED"},
    }


def place_order(session: Session, user, profile, confirmation_id: uuid.UUID, confirm_high_value: bool) -> dict:
    confirmation = session.execute(
        select(Confirmation).where(
            Confirmation.id == confirmation_id,
            Confirmation.user_id == user.id,
        ).with_for_update()
    ).scalar_one_or_none()
    if confirmation is None:
        raise ApiError(404, "confirmation_not_found", "confirmation not found")
    if confirmation.used_at is not None:
        raise ApiError(409, "confirmation_used", "confirmation has already been used")
    if confirmation.invalidated_at is not None:
        raise ApiError(409, "confirmation_invalidated", "confirmation has been invalidated")
    timestamp = now()
    if confirmation.expires_at <= timestamp:
        raise ApiError(409, "confirmation_expired", "confirmation has expired")
    if confirmation.requires_high_value and confirm_high_value is not True:
        raise ApiError(409, "high_value_confirmation_required", f"the total ₹{confirmation.total} requires an explicit high-value confirmation")

    cart = get_or_create_cart(session, user.id)
    items, restaurant = rerun_order_rules(session, cart, profile)
    total = sum(dish.price * item.quantity for dish, item in items)
    current_fingerprint = fingerprint(user.id, restaurant.id, items, total)
    if current_fingerprint != confirmation.fingerprint:
        confirmation.invalidated_at = timestamp
        session.flush()
        raise ApiError(409, "cart_changed", "cart has changed since preview")

    prep = max(dish.prep_minutes for dish, _ in items)
    travel = travel_minutes(distance_to_user(restaurant, profile))
    eta = prep + travel
    if profile.address_line or profile.lat is not None:
        delivery_address = {
            "line": profile.address_line,
            "lat": profile.lat,
            "lng": profile.lng,
            "city": profile.city,
        }
    else:
        lat, lng = DEFAULT_CITY_POINTS.get(profile.city, DEFAULT_CITY_POINTS["Bengaluru"])
        delivery_address = {"line": None, "lat": lat, "lng": lng, "city": profile.city}

    order = Order(
        user_id=user.id,
        restaurant_id=restaurant.id,
        total=total,
        prep_minutes=prep,
        eta_minutes=eta,
        delivery_address=delivery_address,
        placed_at=timestamp,
        confirmation_id=confirmation.id,
    )
    session.add(order)
    session.flush()
    for dish, item in items:
        session.add(OrderItem(
            order_id=order.id,
            dish_id=dish.id,
            name=dish.name,
            unit_price=dish.price,
            quantity=item.quantity,
        ))
    confirmation.used_at = timestamp
    confirmation.order_id = order.id
    cart_items_for_delete = session.scalars(
        select(CartItem).where(
            CartItem.cart_id == cart.id
        )
    ).all()
    for item in cart_items_for_delete:
        session.delete(item)
    cart.restaurant_id = None
    cart.updated_at = timestamp
    session.flush()
    return order


def list_orders(session: Session, user) -> list[dict]:
    orders = session.scalars(
        select(Order).where(Order.user_id == user.id).order_by(Order.placed_at.desc())
    ).all()
    return [order_response(session, order) for order in orders]


def get_order(session: Session, user, order_id: uuid.UUID) -> dict:
    order = session.execute(
        select(Order).where(Order.id == order_id, Order.user_id == user.id)
    ).scalar_one_or_none()
    if order is None:
        raise ApiError(404, "order_not_found", "order not found")
    return order_response(session, order)


def cancel_order(session: Session, user, order_id: uuid.UUID) -> dict:
    order = session.execute(
        select(Order).where(Order.id == order_id, Order.user_id == user.id).with_for_update()
    ).scalar_one_or_none()
    if order is None:
        raise ApiError(404, "order_not_found", "order not found")
    status = compute_status(order.placed_at, now(), order.prep_minutes, order.eta_minutes, order.cancelled_at, settings.sim_speed)
    if order.cancelled_at is not None:
        raise ApiError(409, "already_cancelled", "order has already been cancelled")
    if status not in {"PLACED", "ACCEPTED"}:
        raise ApiError(409, "cannot_cancel", f"cannot cancel order in {status} status")
    order.cancelled_at = now()
    session.flush()
    return order_response(session, order)
