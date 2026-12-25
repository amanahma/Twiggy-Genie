import asyncio
import uuid
from collections import defaultdict, deque
from time import monotonic

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_session
from app.errors import ApiError
from app.models import ApiToken, User
from app.schemas import EvalTokenInput
from app.security import create_token, hash_token
from app.services.profile import build_profile

router = APIRouter(prefix="/api/eval", tags=["eval"])
_calls: dict[str, deque[float]] = defaultdict(deque)


@router.post("/token")
def eval_token(body: EvalTokenInput, request: Request, session: Session = Depends(get_session)):
    if not settings.eval_token_enabled:
        raise ApiError(404, "eval_token_disabled", "eval tokens are disabled")
    ip = request.client.host if request.client else "unknown"
    cutoff = monotonic() - 60
    bucket = _calls[ip]
    while bucket and bucket[0] < cutoff:
        bucket.popleft()
    if len(bucket) >= settings.eval_token_rate_limit:
        raise ApiError(429, "rate_limited", "too many eval token requests")
    bucket.append(monotonic())

    user = User(
        email=f"eval-{uuid.uuid4()}@eval.twiggy.local",
        password_hash=None,
        name="Evaluation User",
        is_eval=True,
    )
    session.add(user)
    session.flush()
    build_profile(
        user,
        session,
        diet=body.diet,
        allergens=body.allergens,
        budget=body.budget,
        city=body.city,
    )
    token = create_token()
    session.add(ApiToken(user_id=user.id, token_hash=hash_token(token), label="eval"))
    session.commit()
    return {"token": token}
