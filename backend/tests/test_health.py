from app import db
from app.main import app
from app.routers.health import ping


def test_ping_is_database_independent():
    assert ping() == {"ok": True}
    route = next(route for route in app.routes if getattr(route, "path", None) == "/api/ping")
    assert route.dependant.dependencies == []


def test_database_connection_retries_briefly(monkeypatch):
    class Dialect:
        calls = 0

        def connect(self, *_args, **_kwargs):
            self.calls += 1
            if self.calls < 3:
                raise ConnectionError("temporary connection failure")
            return "connected"

    dialect = Dialect()
    monkeypatch.setattr(db.time, "sleep", lambda _delay: None)
    assert db.connect_with_short_retry(dialect, None, (), {}) == "connected"
    assert dialect.calls == 3
