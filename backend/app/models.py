from datetime import UTC, datetime

from sqlmodel import Field, SQLModel


def utcnow() -> datetime:
    return datetime.now(UTC)


class StravaToken(SQLModel, table=True):
    """The connected athlete (single-user app: at most one row)."""

    athlete_id: int = Field(primary_key=True)
    firstname: str = ""
    lastname: str = ""
    access_token: str
    refresh_token: str
    expires_at: int  # unix seconds
    scope: str = ""


class SavedSegment(SQLModel, table=True):
    """A segment I collected. Only what I typed in is kept for good: its number
    and my ticks."""

    id: int = Field(primary_key=True)
    added_at: datetime = Field(default_factory=utcnow)
    gone: bool = False  # Strava didn't know it (deleted or private) at the last sync
    all_out: bool = False  # my PR was a real effort: it can tell my level
    trail: bool = False
    technical: bool = False


class SegmentDetails(SQLModel, table=True):
    """What Strava says about a segment. Its API policy allows caching this for 7 days at
    most: see app/library.py for the refresh and the deletion."""

    id: int = Field(primary_key=True)  # same as SavedSegment.id
    fetched_at: datetime = Field(default_factory=utcnow, index=True)
    name: str = ""
    distance: float = 0  # metres
    avg_grade: float = 0  # %
    climb_category: int = 0  # 0 = not categorised ... 5 = HC
    polyline: str = ""  # Google encoded polyline
    flat_distance: float = 0  # metres on the flat that would cost the same effort
    total_elevation_gain: float | None = None
    max_grade: float | None = None
    hazardous: bool | None = None
    city: str | None = None
    kom_raw: str | None = None  # as Strava sends it, e.g. "4:56"
    kom_time: int | None = None  # seconds
    qom_time: int | None = None
    overall_time: int | None = None
    effort_count: int | None = None  # all athletes
    athlete_count: int | None = None
    pr_time: int | None = None  # my best, seconds
    pr_date: str | None = None
    my_effort_count: int | None = None
