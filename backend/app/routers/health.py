from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_session
from app.models import Dish, Restaurant

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/ping")
def ping() -> dict[str, bool]:
    return {"ok": True}


@router.get("/health")
def health(session: Session = Depends(get_session)):
    restaurants = session.scalar(select(func.count()).select_from(Restaurant)) or 0
    dishes = session.scalar(select(func.count()).select_from(Dish)) or 0
    return {"ok": True, "restaurants": restaurants, "dishes": dishes}
