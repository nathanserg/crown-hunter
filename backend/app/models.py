from datetime import UTC, datetime

from sqlmodel import Field, SQLModel

RUN = "Run"  # Strava's activity_type for running segments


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


class Activity(SQLModel, table=True):
    """One of my runs. Its segment efforts feed the segment library."""

    id: int = Field(primary_key=True)
    name: str
    sport_type: str
    start_date: datetime = Field(index=True)
    imported_at: datetime | None = None  # segments read from it


class SyncCursor(SQLModel, table=True):
    """How far a sync got (e.g. date of the last listed activity, unix seconds)."""

    name: str = Field(primary_key=True)
    value: int


class Segment(SQLModel, table=True):
    """The segment library: segments from my runs, my starred ones and pasted links."""

    id: int = Field(primary_key=True)
    activity_type: str = Field(index=True)  # "Run", "Ride"...
    name: str
    distance: float  # metres
    avg_grade: float  # %
    elev_difference: float  # metres, highest minus lowest point
    climb_category: int  # 0 = not categorised ... 5 = HC
    start_lat: float = Field(index=True)
    start_lng: float = Field(index=True)
    end_lat: float
    end_lng: float
    polyline: str  # Google encoded polyline ("" until the details are fetched)
    starred: bool = False
    added_at: datetime = Field(default_factory=utcnow)

    # Filled by the segment details call (one API call per segment)
    details_fetched_at: datetime | None = None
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
