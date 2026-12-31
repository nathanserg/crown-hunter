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
    _add_prediction_columns(engine)
    if inspect(engine).has_table("segment"):
        # Before 2027, one table held both my list and Strava's data. Keep the list; the
        # rest is fetched again.
        with engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO savedsegment (id, added_at, gone, all_out, trail, technical) "
                    "SELECT id, added_at, 0, 0, 0, 0 FROM segment "
                    "WHERE id NOT IN (SELECT id FROM savedsegment)"
                )
            )
            connection.execute(text("DROP TABLE segment"))


def _add_prediction_columns(engine: Engine) -> None:
    def columns(table: str) -> set[str]:
        return {c["name"] for c in inspect(engine).get_columns(table)}

    with engine.begin() as connection:
        for name in {"all_out", "trail", "technical"} - columns("savedsegment"):
            connection.execute(
                text(f"ALTER TABLE savedsegment ADD COLUMN {name} BOOLEAN NOT NULL DEFAULT 0")
            )
        if "flat_distance" not in columns("segmentdetails"):
            connection.execute(text("DELETE FROM segmentdetails"))  # a cache: fetched again
            connection.execute(
                text("ALTER TABLE segmentdetails ADD COLUMN flat_distance FLOAT NOT NULL DEFAULT 0")
            )


def get_session() -> Iterator[Session]:
    with Session(get_engine()) as session:
        yield session
