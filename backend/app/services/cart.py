from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.clock import now
from app.errors import ApiError
from app.geo import distance_to_user, travel_minutes
from app.models import Cart, CartItem, Confirmation, Dish, Restaurant
from app.rules import dish_block_reason


def get_or_create_cart(session: Session, user_id) -> Cart:
    cart = session.execute(select(Cart).where(Cart.user_id == user_id)).scalar_one_or_none()
    if cart is None:
        cart = Cart(user_id=user_id)
        session.add(cart)
        session.flush()
    return cart


def invalidate_confirmations(session: Session, user_id) -> None:
    timestamp = now()
    session.execute(
        update(Confirmation)
        .where(
            Confirmation.user_id == user_id,
            Confirmation.used_at.is_(None),
            Confirmation.invalidated_at.is_(None),
        )
        .values(invalidated_at=timestamp)
    )


def cart_items(session: Session, cart: Cart) -> list[tuple[Dish, CartItem]]:
    rows = session.execute(
        select(CartItem, Dish)
        .join(Dish, Dish.id == CartItem.dish_id)
        .where(CartItem.cart_id == cart.id)
        .order_by(Dish.id)
    ).all()
    return [(dish, item) for item, dish in rows]


def validate_cart_items(session: Session, cart: Cart, profile) -> tuple[list[tuple[Dish, CartItem]], Restaurant | None]:
    items = cart_items(session, cart)
    if not items:
        return [], None
    restaurant = session.get(Restaurant, cart.restaurant_id)
    if restaurant is None:
        raise ApiError(404, "restaurant_not_found", "restaurant not found")
    if not restaurant.is_open:
        raise ApiError(409, "restaurant_closed", "restaurant is closed")
    for dish, item in items:
        if isinstance(item.quantity, bool) or not isinstance(item.quantity, int) or not 1 <= item.quantity <= 20:
            raise ApiError(422, "bad_quantity", "quantity must be a whole number from 1 to 20")
        reason = dish_block_reason(profile, dish)
        if reason and reason.startswith("not suitable"):
            raise ApiError(422, "blocked_diet", f"blocked: {reason}")
        if reason:
            raise ApiError(422, "blocked_allergen", f"blocked: {reason}")
    return items, restaurant


def cart_view(session: Session, cart: Cart, profile) -> dict:
    items, restaurant = validate_cart_items(session, cart, profile)
    result_items = []
    subtotal = 0
    prep_values = []
    for dish, item in items:
        line_total = dish.price * item.quantity
        subtotal += line_total
        prep_values.append(dish.prep_minutes)
        result_items.append({
            "dish_id": dish.id,
            "name": dish.name,
            "unit_price": dish.price,
            "quantity": item.quantity,
            "line_total": line_total,
        })
    eta = 0
    if restaurant:
        travel = travel_minutes(distance_to_user(restaurant, profile))
        eta = max(prep_values) + travel
    return {
        "items": result_items,
        "restaurant": restaurant.id if restaurant else None,
        "subtotal": subtotal,
        "total": subtotal,
        "budget": profile.budget,
        "over_budget": subtotal > profile.budget,
        "requires_high_value": subtotal > 2000,
        "eta_minutes": eta,
    }


def clear_cart(session: Session, cart: Cart) -> None:
    session.query(CartItem).filter(CartItem.cart_id == cart.id).delete()
    cart.restaurant_id = None
    cart.updated_at = now()
    session.flush()


def add_or_set_cart_item(
    session: Session,
    profile,
    cart: Cart,
    dish_id: str,
    quantity: int,
    mode: str,
    replace_cart: bool,
) -> dict:
    dish = session.get(Dish, dish_id)
    if dish is None:
        raise ApiError(404, "dish_not_found", "dish not found")
    restaurant = session.get(Restaurant, dish.restaurant_id)
    if restaurant is None:
        raise ApiError(404, "restaurant_not_found", "restaurant not found")
    if not restaurant.is_open:
        raise ApiError(409, "restaurant_closed", "restaurant is closed")
    reason = dish_block_reason(profile, dish)
    if reason and reason.startswith("not suitable"):
        raise ApiError(422, "blocked_diet", f"blocked: {reason}")
    if reason:
        raise ApiError(422, "blocked_allergen", f"blocked: {reason}")

    if isinstance(quantity, bool) or not isinstance(quantity, int):
        raise ApiError(422, "bad_quantity", "quantity must be a whole number")
    if mode == "add":
        if quantity < 1 or quantity > 20:
            raise ApiError(422, "bad_quantity", "quantity must be a whole number from 1 to 20")
    else:
        if quantity < 0 or quantity > 20:
            raise ApiError(422, "bad_quantity", "quantity must be a whole number from 0 to 20")

    if cart.restaurant_id:
        has_remaining_item = session.execute(
            select(CartItem).where(CartItem.cart_id == cart.id)
        ).first()
        if has_remaining_item is None:
            cart.restaurant_id = None

    if cart.restaurant_id and cart.restaurant_id != restaurant.id:
        if not replace_cart:
            raise ApiError(409, "cart_has_other_restaurant", "cart has dishes from another restaurant")
        clear_cart(session, cart)

    current = session.execute(
        select(CartItem).where(CartItem.cart_id == cart.id, CartItem.dish_id == dish_id)
    ).scalar_one_or_none()
    resulting_quantity = quantity if mode == "set" else (current.quantity + quantity if current else quantity)
    if resulting_quantity < 0 or resulting_quantity > 20:
        raise ApiError(422, "bad_quantity", "resulting quantity must stay from 1 to 20")
    if mode == "set" and quantity == 0:
        if current:
            session.delete(current)
    elif mode == "set":
        if current:
            current.quantity = resulting_quantity
        else:
            session.add(CartItem(cart_id=cart.id, dish_id=dish_id, quantity=resulting_quantity))
    else:
        if current:
            current.quantity = resulting_quantity
        else:
            session.add(CartItem(cart_id=cart.id, dish_id=dish_id, quantity=resulting_quantity))

    cart.restaurant_id = restaurant.id
    cart.updated_at = now()
    if mode == "set" and quantity == 0:
        remaining = session.execute(select(CartItem).where(CartItem.cart_id == cart.id)).first()
        if remaining is None:
            cart.restaurant_id = None
    invalidate_confirmations(session, getattr(profile, "user_id", cart.user_id))
    session.flush()
    return cart_view(session, cart, profile)
