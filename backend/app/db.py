from collections.abc import Generator
import time

from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from app.config import settings

engine = create_engine(settings.database_url, pool_pre_ping=True)


@event.listens_for(engine, "do_connect")
def connect_with_short_retry(dialect, connection_record, cargs, cparams):
    for attempt in range(3):
        try:
            return dialect.connect(*cargs, **cparams)
        except Exception:
            if attempt == 2:
                raise
            time.sleep(0.25)


SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_session() -> Generator[Session, None, None]:
    with SessionLocal() as session:
        yield session
