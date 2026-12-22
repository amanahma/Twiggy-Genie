from app.geo import haversine_km, travel_minutes
from app.services.orders import compute_status
from app.config import Settings


def test_haversine_and_travel():
    assert abs(haversine_km(12.9716, 77.5946, 19.0760, 72.8777) - 845.0) < 100
    assert travel_minutes(0) == 5
    assert travel_minutes(5) == 17
    assert travel_minutes(12.5) == 35


def test_status_table():
    from datetime import datetime, timedelta, timezone
    placed = datetime(2026, 1, 1, tzinfo=timezone.utc)
    cases = [(0, "PLACED"), (0.9, "PLACED"), (1, "ACCEPTED"), (2.9, "ACCEPTED"), (3, "PREPARING"), (12.9, "PREPARING"), (13, "OUT_FOR_DELIVERY"), (19.9, "OUT_FOR_DELIVERY"), (20, "DELIVERED"), (120, "DELIVERED")]
    prep, eta = 10, 20
    for minutes, expected in cases:
        now = placed + timedelta(minutes=minutes)
        assert compute_status(placed, now, prep, eta, None, 1.0) == expected


def test_database_url_neon_normalization(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgres://user@host/db?sslmode=require")
    settings = Settings()
    assert settings.database_url == "postgresql+psycopg://user@host/db?sslmode=require"
