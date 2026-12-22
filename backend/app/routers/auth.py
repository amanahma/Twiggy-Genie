import uuid

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.clock import now
from app.db import get_session
from app.errors import ApiError
from app.models import ApiToken, Profile, User
from app.schemas import LoginInput, SignupInput
from app.security import create_token, current_user, hash_password, hash_token, verify_password
from app.services.profile import build_profile

router = APIRouter(prefix="/api/auth", tags=["auth"])


def create_session_token(session: Session, user: User) -> str:
    token = create_token()
    session.add(ApiToken(user_id=user.id, token_hash=hash_token(token), label="session"))
    session.flush()
    return token


def user_response(user: User, profile: Profile) -> dict:
    return {
        "user": {"id": str(user.id), "email": user.email, "name": user.name, "is_eval": user.is_eval},
    }


@router.post("/signup")
def signup(body: SignupInput, session: Session = Depends(get_session)):
    email = str(body.email).strip().lower()
    existing = session.execute(select(User).where(User.email == email)).scalar_one_or_none()
    if existing:
        raise ApiError(409, "email_taken", "email is already registered")
    user = User(email=email, password_hash=hash_password(body.password), name=body.name.strip())
    session.add(user)
    session.flush()
    profile = build_profile(user, session)
    token = create_session_token(session, user)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise ApiError(409, "email_taken", "email is already registered")
    session.refresh(user)
    session.refresh(profile)
    return {"token": token, **user_response(user, profile)}


@router.post("/login")
def login(body: LoginInput, session: Session = Depends(get_session)):
    email = str(body.email).strip().lower()
    user = session.execute(select(User).where(User.email == email, User.is_eval.is_(False))).scalar_one_or_none()
    if user is None or user.password_hash is None or not verify_password(user.password_hash, body.password):
        raise ApiError(401, "invalid_credentials", "email or password is incorrect")
    profile = session.get(Profile, user.id)
    if profile is None:
        raise ApiError(401, "invalid_credentials", "email or password is incorrect")
    token = create_session_token(session, user)
    session.commit()
    session.refresh(user)
    session.refresh(profile)
    return {"token": token, **user_response(user, profile)}


@router.post("/logout")
def logout(auth=Depends(current_user), session: Session = Depends(get_session)):
    _, _, token_row = auth
    token_row.revoked_at = now()
    session.commit()
    return {"ok": True}
