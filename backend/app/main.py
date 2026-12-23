import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError

from app.config import settings
from app.errors import ApiError
from app.routers import auth, cart, catalog, eval, genie, health, orders, profile
from app.db import engine
from app.models import Base
from app.mcp_server import mcp
from app.mcp_auth import MCPAuthMiddleware

logger = logging.getLogger(__name__)
_mcp_lifespan_started = False


def create_tables() -> None:
    try:
        Base.metadata.create_all(engine)
    except OperationalError:
        logger.exception("Database unavailable during startup; database-independent routes remain available")


@asynccontextmanager
async def lifespan(_: FastAPI):
    global _mcp_lifespan_started, mcp_app
    create_tables()
    if _mcp_lifespan_started:
        mcp._session_manager = None
        mcp_app = mcp.streamable_http_app()
        for middleware in app.user_middleware:
            if middleware.cls is MCPAuthMiddleware:
                middleware.kwargs["mcp_app"] = mcp_app
        app.middleware_stack = None
    async with mcp.session_manager.run():
        _mcp_lifespan_started = True
        yield


mcp_app = mcp.streamable_http_app()
app = FastAPI(title="Twiggy Genie API", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(MCPAuthMiddleware, mcp_app=mcp_app)


@app.exception_handler(ApiError)
async def api_error_handler(_: Request, exc: ApiError):
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": {"code": exc.code, "message": exc.message}},
    )


@app.exception_handler(RequestValidationError)
async def validation_error_handler(_: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=422,
        content={"error": {"code": "validation_error", "message": "invalid request"}},
    )


@app.exception_handler(Exception)
async def internal_error_handler(_: Request, __: Exception):
    return JSONResponse(
        status_code=500,
        content={"error": {"code": "internal_error", "message": "internal server error"}},
    )


app.include_router(auth.router)
app.include_router(profile.router)
app.include_router(eval.router)
app.include_router(catalog.router)
app.include_router(cart.router)
app.include_router(orders.router)
app.include_router(genie.router)
app.include_router(health.router)
