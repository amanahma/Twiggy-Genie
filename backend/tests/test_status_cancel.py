from datetime import datetime, timedelta, timezone

from app.services.orders import compute_status


def test_status_timeline_table():
    placed = datetime(2026, 1, 1, tzinfo=timezone.utc)
    prep = 10
    eta = 20
    cases = [
        (0, "PLACED"),
        (0.9, "PLACED"),
        (1, "ACCEPTED"),
        (2.9, "ACCEPTED"),
        (3, "PREPARING"),
        (12.9, "PREPARING"),
        (13, "OUT_FOR_DELIVERY"),
        (19.9, "OUT_FOR_DELIVERY"),
        (20, "DELIVERED"),
        (120, "DELIVERED"),
    ]
    for elapsed, expected in cases:
        result = compute_status(placed, placed + timedelta(minutes=elapsed), prep, eta, None, 1.0)
        assert result == expected


def test_cancelled_status_is_terminal():
    placed = datetime(2026, 1, 1, tzinfo=timezone.utc)
    cancelled = placed + timedelta(minutes=0.5)
    result = compute_status(placed, placed + timedelta(days=1), 10, 20, cancelled, 1.0)
    assert result == "CANCELLED"
