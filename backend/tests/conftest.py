import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from app.strava import NotFound


@pytest.fixture
def session():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    SQLModel.metadata.create_all(engine)
    with Session(engine) as s:
        yield s


def details(seg_id: int, kom="5:00", pr=None, efforts=0, **extra) -> dict:
    """A segment as Strava sends it."""
    stats = {"effort_count": efforts}
    if pr is not None:
        stats["pr_elapsed_time"] = pr
    return {
        "id": seg_id,
        "name": f"Seg {seg_id}",
        "activity_type": "Run",
        "distance": 1000.0,
        "average_grade": 2.0,
        "climb_category": 0,
        "total_elevation_gain": 25.0,
        "hazardous": False,
        "xoms": {"kom": kom},
        "athlete_segment_stats": stats,
        "map": {"polyline": "detailed"},
        "athlete_count": 50,
        **extra,
    }


class FakeApi:
    """Stands in for StravaApi. `budget` = calls before the rate limit hits."""

    def __init__(self, budget: int = 1000):
        self.budget = budget
        self.calls = 0
        self.details: dict[int, dict] = {}
        self.profiles: dict[int, dict | list] = {}

    def _spend(self) -> bool:
        if self.calls >= self.budget:
            return False
        self.calls += 1
        return True

    async def segment(self, segment_id):
        if not self._spend():
            return None
        if segment_id not in self.details:
            raise NotFound(str(segment_id))
        return self.details[segment_id]

    async def streams(self, segment_id):
        """Costs a call like the real one."""
        if not self._spend():
            return None
        if segment_id not in self.profiles:
            raise NotFound(str(segment_id))
        return self.profiles[segment_id]
