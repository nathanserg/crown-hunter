from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import event, inspect, text
from sqlalchemy.engine import Engine
from sqlmodel import Session, SQLModel, create_engine

from app import models  # noqa: F401  (registers the tables)
from app.config import get_settings


def make_engine(url: str) -> Engine:
    engine = create_engine(url, connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def _sqlite_pragmas(dbapi_connection, _record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")  # readers don't block the writer
        cursor.execute("PRAGMA secure_delete=ON")  # deleted Strava data is really erased
        cursor.close()

    return engine


@lru_cache
def get_engine() -> Engine:
    path = get_settings().db_path
    path.parent.mkdir(parents=True, exist_ok=True)
    return make_engine(f"sqlite:///{path.as_posix()}")


def init_db(engine: Engine | None = None) -> None:
    """Create missing tables. create_all doesn't change existing ones: a new column needs an
    ALTER TABLE, because the file holds the list of segments I collected by hand."""
    engine = engine or get_engine()
    SQLModel.metadata.create_all(engine)
    if inspect(engine).has_table("segment"):
        # Before 2027, one table held both my list and Strava's data. Keep the list; the
        # rest is fetched again.
        with engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT OR IGNORE INTO savedsegment (id, added_at, gone) "
                    "SELECT id, added_at, 0 FROM segment"
                )
            )
            connection.execute(text("DROP TABLE segment"))


def get_session() -> Iterator[Session]:
    with Session(get_engine()) as session:
        yield session
