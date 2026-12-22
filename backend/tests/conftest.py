import os
import sys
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
        connection.execute(text("TRUNCATE order_items, orders, confirmations, cart_items, carts, api_tokens, profiles, users RESTART IDENTITY CASCADE"))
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
def data_dir() -> Path:
    return PROJECT_ROOT / "twiggy_genie_v1"


@pytest.fixture(scope="session", autouse=True)
def seed_catalog(test_engine, data_dir) -> Generator[None, None, None]:
    from scripts.seed import seed_database
    seed_database(test_engine, data_dir)
    yield
