import uuid
import asyncio
import json
import time

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.clock import now
from app.config import settings
from app.db import SessionLocal, get_session
from app.errors import ApiError
from app.models import Order
from app.schemas import PlaceOrderInput
from app.security import current_user
from app.services.orders import (
    cancel_order,
    compute_status,
    create_preview,
    get_order,
    list_orders,
    place_order,
)

router = APIRouter(prefix="/api/orders", tags=["orders"])
ORDER_STATUS_STAGES = ("PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED")


def _status_transitions(previous: str | None, current: str) -> list[str]:
    if current == "CANCELLED":
        return [current] if previous != current else []
    if current not in ORDER_STATUS_STAGES:
        return [current] if previous != current else []

    current_index = ORDER_STATUS_STAGES.index(current)
    previous_index = ORDER_STATUS_STAGES.index(previous) if previous in ORDER_STATUS_STAGES else -1
    if current_index <= previous_index:
        return []
    return list(ORDER_STATUS_STAGES[previous_index + 1:current_index + 1])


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


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, separators=(',', ':'))}\n\n"


@router.get("/{order_id}/events")
def order_events(order_id: uuid.UUID, auth=Depends(current_user), session: Session = Depends(get_session)):
    user, _, _ = auth
    initial = session.execute(
        select(Order).where(
            Order.id == order_id,
            Order.user_id == user.id,
        )
    ).scalar_one_or_none()
    if initial is None:
        raise ApiError(404, "order_not_found", "order not found")
    order_id_value = initial.id
    user_id = user.id

    async def stream():
        started = time.monotonic()
        last_status = None
        last_keepalive = started
        while time.monotonic() - started < 20 * 60:
            with SessionLocal() as db:
                order = db.get(Order, order_id_value)
                if order is None or order.user_id != user_id:
                    return
                status = compute_status(
                    order.placed_at, now(), order.prep_minutes, order.eta_minutes,
                    order.cancelled_at, settings.sim_speed,
                )
                if status != last_status:
                    from app.services.orders import order_response
                    payload = order_response(db, order)
                    for transition in _status_transitions(last_status, status):
                        timeline = payload["timeline"]
                        if transition in ORDER_STATUS_STAGES:
                            transition_index = ORDER_STATUS_STAGES.index(transition)
                            timeline = [
                                {**step, "reached": index <= transition_index}
                                for index, step in enumerate(timeline)
                            ]
                        yield _sse("status", {
                            "status": transition,
                            "minutes_remaining": payload["minutes_remaining"],
                            "timeline": timeline,
                        })
                    last_status = status
                    if status in {"DELIVERED", "CANCELLED"}:
                        return
            current = time.monotonic()
            if current - last_keepalive >= 15:
                yield ": keep-alive\n\n"
                last_keepalive = current
            await asyncio.sleep(1)

    return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})
