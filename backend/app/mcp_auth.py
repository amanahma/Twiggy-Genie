import hashlib
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Awaitable, Callable
from uuid import UUID

import anyio
from fastapi.responses import JSONResponse
from sqlalchemy import select

from app.db import SessionLocal
from app.models import ApiToken, Profile, User
from app.clock import now


@dataclass(frozen=True)
class MCPIdentity:
    user_id: UUID


mcp_identity: ContextVar[MCPIdentity | None] = ContextVar("mcp_identity", default=None)


def resolve_bearer_token(authorization: str | None) -> MCPIdentity:
    if not authorization or not authorization.startswith("Bearer "):
        raise LookupError("missing or invalid bearer token")
    token = authorization.removeprefix("Bearer ").strip()
    if not token:
        raise LookupError("missing or invalid bearer token")
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()

    with SessionLocal() as session:
        row = session.execute(
            select(ApiToken).where(
                ApiToken.token_hash == token_hash,
                ApiToken.revoked_at.is_(None),
            )
        ).scalar_one_or_none()
        if row is None:
            raise LookupError("missing or invalid bearer token")
        row.last_used_at = now()
        user = session.get(User, row.user_id)
        profile = session.get(Profile, row.user_id)
        if user is None or profile is None:
            raise LookupError("missing or invalid bearer token")
        session.commit()
        return MCPIdentity(user_id=row.user_id)


class MCPAuthMiddleware:
    def __init__(self, app, mcp_app):
        self.app = app
        self.mcp_app = mcp_app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope.get("path") in {"", "/"}:
            pass
        if scope["type"] != "http" or scope.get("path") not in {"/mcp", "/mcp/"}:
            await self.app(scope, receive, send)
            return

        headers = {key.decode("latin-1").lower(): value.decode("latin-1")
                   for key, value in scope.get("headers", [])}
        authorization = headers.get("authorization")
        try:
            identity = await anyio.to_thread.run_sync(resolve_bearer_token, authorization)
        except LookupError:
            response = JSONResponse(
                status_code=401,
                content={"error": {"code": "unauthorized", "message": "missing or invalid bearer token"}},
                headers={"WWW-Authenticate": "Bearer"},
            )
            await response(scope, receive, send)
            return

        token = mcp_identity.set(identity)
        try:
            rewritten = dict(scope)
            rewritten["path"] = "/"
            rewritten["raw_path"] = b"/"
            rewritten["root_path"] = ""
            await self.mcp_app(rewritten, receive, send)
        finally:
            mcp_identity.reset(token)
