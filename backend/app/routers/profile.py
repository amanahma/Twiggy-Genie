from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db import get_session
from app.security import current_user
from app.schemas import ProfileUpdateInput
from app.services.profile import (
    build_profile,
    normalize_allergens,
    normalize_city,
    normalize_diet,
)

router = APIRouter(prefix="/api/me", tags=["profile"])


def response(user, profile):
    address = None
    if profile.address_line is not None or profile.lat is not None or profile.lng is not None:
        address = {"line": profile.address_line, "lat": profile.lat, "lng": profile.lng}
    return {
        "user": {"id": str(user.id), "email": user.email, "name": user.name, "is_eval": user.is_eval},
        "profile": {
            "diet": profile.diet,
            "allergens": profile.allergens,
            "unknown_allergens": profile.unknown_allergens,
            "budget": profile.budget,
            "city": profile.city,
            "address": address,
        },
    }


@router.get("")
def me(auth=Depends(current_user)):
    user, profile, _ = auth
    return response(user, profile)


@router.get("/profile")
def get_profile(auth=Depends(current_user)):
    user, profile, _ = auth
    return response(user, profile)["profile"]


@router.put("/profile")
def update_profile(body: ProfileUpdateInput, auth=Depends(current_user), session: Session = Depends(get_session)):
    user, profile, _ = auth
    if body.diet is not None:
        profile.diet = normalize_diet(body.diet)
    if body.allergens is not None:
        known, unknown = normalize_allergens(body.allergens)
        profile.allergens = known
        profile.unknown_allergens = unknown
    if body.budget is not None:
        profile.budget = body.budget
    if body.city is not None:
        profile.city = normalize_city(body.city)
    if body.address is not None:
        profile.address_line = body.address.line
        profile.lat = body.address.lat
        profile.lng = body.address.lng
    session.commit()
    session.refresh(profile)
    return response(user, profile)["profile"]
