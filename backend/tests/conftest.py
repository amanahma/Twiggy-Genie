import os
import socket
import sys
import threading
import time
from collections.abc import Generator
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_DIR.parent
sys.path.insert(0, str(BACKEND_DIR))
sys.path.insert(0, str(PROJECT_ROOT))

from app.db import get_session  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Base  # noqa: E402

TEST_DATABASE_URL = os.getenv(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://postgres:postgres@localhost:5432/twiggy_test",
)
test_db_engine = create_engine(TEST_DATABASE_URL, pool_pre_ping=True)
TestSession = sessionmaker(bind=test_db_engine, autoflush=False, expire_on_commit=False)


@pytest.fixture(scope="session")
def test_engine():
    return test_db_engine


@pytest.fixture(scope="session", autouse=True)
def create_database_tables() -> Generator[None, None, None]:
    Base.metadata.create_all(test_db_engine)
    yield


@pytest.fixture(autouse=True)
def clean_user_tables() -> Generator[None, None, None]:
    with test_db_engine.begin() as connection:
        connection.execute(text("TRUNCATE genie_conversations, order_items, orders, confirmations, cart_items, carts, api_tokens, profiles, users RESTART IDENTITY CASCADE"))
    yield


@pytest.fixture
def db_session() -> Generator[Session, None, None]:
    with TestSession() as session:
        yield session


@pytest.fixture
def client() -> Generator[TestClient, None, None]:
    def override_session() -> Generator[Session, None, None]:
        with TestSession() as session:
            yield session

    app.dependency_overrides[get_session] = override_session
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture(scope="session")
def genie_mcp_url(test_engine) -> Generator[str, None, None]:
    import uvicorn

    from app import mcp_auth, mcp_server

    test_sessions = sessionmaker(bind=test_db_engine, autoflush=False, expire_on_commit=False)
    original_auth_sessions = mcp_auth.SessionLocal
    original_tool_sessions = mcp_server.SessionLocal
    mcp_auth.SessionLocal = test_sessions
    mcp_server.SessionLocal = test_sessions

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("127.0.0.1", 0))
    sock.listen(128)
    port = sock.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning", lifespan="on", access_log=False))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    deadline = time.monotonic() + 20
    while not server.started and time.monotonic() < deadline:
        if not thread.is_alive():
            pytest.fail("Genie MCP test server exited before startup")
        time.sleep(0.05)
    if not server.started:
        server.should_exit = True
        thread.join(timeout=5)
        pytest.fail("Genie MCP test server did not start")

    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        mcp_auth.SessionLocal = original_auth_sessions
        mcp_server.SessionLocal = original_tool_sessions
        if thread.is_alive():
            pytest.fail("Genie MCP test server did not stop")


@pytest.fixture(scope="session")
def data_dir() -> Path:
    return PROJECT_ROOT / "twiggy_genie_v1"


@pytest.fixture(scope="session", autouse=True)
def seed_catalog(test_engine, data_dir) -> Generator[None, None, None]:
    from scripts.seed import seed_database
    seed_database(test_engine, data_dir)
    yield
