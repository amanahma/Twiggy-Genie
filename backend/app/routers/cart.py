from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_session
from app.errors import ApiError
from app.models import CartItem
from app.schemas import CartItemInput
from app.security import current_user
from app.services.cart import (
    add_or_set_cart_item,
    cart_view,
    clear_cart,
    get_or_create_cart,
    invalidate_confirmations,
)

router = APIRouter(prefix="/api/cart", tags=["cart"])


@router.get("")
def view_cart(auth=Depends(current_user), session: Session = Depends(get_session)):
    user, profile, _ = auth
    cart = get_or_create_cart(session, user.id)
    session.commit()
    return cart_view(session, cart, profile)


@router.post("/items")
def add_item(body: CartItemInput, auth=Depends(current_user), session: Session = Depends(get_session)):
    user, profile, _ = auth
    cart = get_or_create_cart(session, user.id)
    try:
        result = add_or_set_cart_item(
            session, profile, cart, body.dish_id, body.quantity, body.mode, body.replace_cart
        )
        session.commit()
        return result
    except Exception:
        session.rollback()
        raise


@router.delete("")
def delete_cart(auth=Depends(current_user), session: Session = Depends(get_session)):
    user, profile, _ = auth
    cart = get_or_create_cart(session, user.id)
    clear_cart(session, cart)
    invalidate_confirmations(session, user.id)
    session.commit()
    return cart_view(session, cart, profile)


@router.delete("/items/{dish_id}")
def remove_item(dish_id: str, auth=Depends(current_user), session: Session = Depends(get_session)):
    user, profile, _ = auth
    cart = get_or_create_cart(session, user.id)
    item = session.execute(
        select(CartItem).where(CartItem.cart_id == cart.id, CartItem.dish_id == dish_id)
    ).scalar_one_or_none()
    if item is None:
        raise ApiError(404, "cart_item_not_found", "cart item not found")
    session.delete(item)
    remaining = session.execute(select(CartItem).where(CartItem.cart_id == cart.id)).first()
    if remaining is None:
        cart.restaurant_id = None
    invalidate_confirmations(session, user.id)
    session.commit()
    return cart_view(session, cart, profile)
