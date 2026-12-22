import sys
from pathlib import Path

from sqlalchemy import func, select

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from app.models import Dish, Restaurant  # noqa: E402
from scripts.seed import seed_database  # noqa: E402


def test_seed_twice_is_idempotent(test_engine, data_dir):
    first = seed_database(test_engine, data_dir)
    second = seed_database(test_engine, data_dir)
    assert first == second == {"restaurants": 120, "dishes": 3000, "closed": 9, "flagged": 8}
    with test_engine.connect() as connection:
        assert connection.scalar(select(func.count()).select_from(Restaurant)) == 120
        assert connection.scalar(select(func.count()).select_from(Dish)) == 3000
        assert connection.scalar(select(Restaurant.id).where(Restaurant.id == "R001")) == "R001"
        assert connection.scalar(select(Restaurant.id).where(Restaurant.id == "R120")) == "R120"
        assert connection.scalar(select(Dish.id).where(Dish.id == "D0001")) == "D0001"
        assert connection.scalar(select(Dish.id).where(Dish.id == "D3000")) == "D3000"
