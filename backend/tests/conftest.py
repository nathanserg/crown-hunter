import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from app.strava import NotFound

PIN = (43.6045, 1.4440)  # Toulouse


@pytest.fixture
def session():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    SQLModel.metadata.create_all(engine)
    with Session(engine) as s:
        yield s


def summary(seg_id: int, lat: float = PIN[0], lng: float = PIN[1], **extra) -> dict:
    """A segment as Strava sends it inside efforts and starred lists."""
    return {
        "id": seg_id,
        "name": f"Seg {seg_id}",
        "activity_type": "Run",
        "distance": 1000.0,
        "average_grade": 2.0,
        "elevation_high": 160.0,
        "elevation_low": 140.0,
        "climb_category": 0,
        "start_latlng": [lat, lng],
        "end_latlng": [lat + 0.005, lng],
        **extra,
    }


def details(seg_id: int = 0, kom="5:00", pr=None, efforts=0, **extra) -> dict:
    stats = {"effort_count": efforts}
    if pr is not None:
        stats["pr_elapsed_time"] = pr
    return {
        **summary(seg_id),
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
        self.starred: list[dict] = []
        self.activity_list: list[dict] = []  # sorted by start_date
        self.activity_details: dict[int, dict] = {}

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

    async def starred_segments(self, page, per_page):
        if not self._spend():
            return None
        return self.starred[(page - 1) * per_page : page * per_page]

    async def activities(self, after, page, per_page):
        if not self._spend():
            return None
        from app.library import _parse_date

        newer = [a for a in self.activity_list if _parse_date(a["start_date"]).timestamp() > after]
        return newer[(page - 1) * per_page : page * per_page]

    async def activity(self, activity_id):
        if not self._spend():
            return None
        if activity_id not in self.activity_details:
            raise NotFound(str(activity_id))
        return self.activity_details[activity_id]
