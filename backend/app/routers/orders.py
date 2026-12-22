import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db import get_session
from app.schemas import PlaceOrderInput
from app.security import current_user
from app.services.orders import (
    cancel_order,
    create_preview,
    get_order,
    list_orders,
    place_order,
)

router = APIRouter(prefix="/api/orders", tags=["orders"])


@router.post("/preview")
def preview(auth=Depends(current_user), session: Session = Depends(get_session)):
    user, profile, _ = auth
    try:
        return create_preview(session, user, profile)
    except Exception:
        session.rollback()
        raise


@router.post("")
def place(body: PlaceOrderInput, auth=Depends(current_user), session: Session = Depends(get_session)):
    user, profile, _ = auth
    try:
        order = place_order(session, user, profile, body.confirmation_id, body.confirm_high_value)
        session.commit()
        session.refresh(order)
        from app.services.orders import order_response
        return order_response(session, order)
    except Exception:
        session.rollback()
        raise


@router.get("")
def orders(auth=Depends(current_user), session: Session = Depends(get_session)):
    user, _, _ = auth
    return list_orders(session, user)


@router.get("/{order_id}")
def order_detail(order_id: uuid.UUID, auth=Depends(current_user), session: Session = Depends(get_session)):
    user, _, _ = auth
    return get_order(session, user, order_id)


@router.post("/{order_id}/cancel")
def cancel(order_id: uuid.UUID, auth=Depends(current_user), session: Session = Depends(get_session)):
    user, _, _ = auth
    try:
        result = cancel_order(session, user, order_id)
        session.commit()
        return result
    except Exception:
        session.rollback()
        raise
