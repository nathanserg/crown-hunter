from datetime import datetime

from pydantic import BaseModel, Field


class Ticks(BaseModel):
    """What I say about a segment. None: leave as it is."""

    all_out: bool | None = None
    trail: bool | None = None
    technical: bool | None = None


class PredictionOut(BaseModel):
    """What I can expect on a segment if I go all-out."""

    time_s: float
    low_s: float  # my time should be between low and high 8 times out of 10
    high_s: float
    chance: float | None  # of beating the KOM, 0 to 1. None: no KOM, or it is mine
    unlike: list[str]  # how it differs from all my references: "length", "steepness"


class SegmentOut(BaseModel):
    id: int
    all_out: bool
    trail: bool
    technical: bool
    name: str
    city: str | None
    distance_m: float
    avg_grade: float
    max_grade: float | None
    elev_gain_m: float | None
    climb_category: int
    hazardous: bool | None
    polyline: str
    kom_time_s: int | None
    kom_pace_s_per_km: float | None
    effort_count: int | None
    athlete_count: int | None
    pr_time_s: int | None
    pr_date: str | None
    my_effort_count: int | None
    updated_at: datetime  # when Strava was last asked
    gap_pct: float | None  # (my PR - KOM) / KOM
    prediction: PredictionOut | None  # None: no all-out segment to tell my level


class MissingSegment(BaseModel):
    """A segment of the collection whose Strava data we don't have."""

    id: int
    all_out: bool
    trail: bool
    technical: bool
    gone: bool  # True: Strava doesn't know it any more. False: not fetched yet


class CheckOut(BaseModel):
    """An all-out segment, predicted from the others."""

    id: int
    predicted_s: float
    error: float  # 0.1 = predicted 10% slower than my real time
    fits: bool


class AccuracyOut(BaseModel):
    references: int  # all-out segments used
    needed: int  # to be able to check
    average_error: float | None  # None: not enough of them
    checks: list[CheckOut]


class SegmentList(BaseModel):
    accuracy: AccuracyOut
    segments: list[SegmentOut]
    missing: list[MissingSegment]


class RateLimitOut(BaseModel):
    used_15min: int
    limit_15min: int
    used_day: int
    limit_day: int
    resets_in_s: int


class AuthStatus(BaseModel):
    configured: bool  # client id / secret are set
    connected: bool
    athlete_name: str | None = None
    redirect_uri: str
    rate_limit: RateLimitOut


class LibraryStatus(BaseModel):
    sync_running: bool
    sync_done: int  # segments refreshed so far...
    sync_total: int  # ...out of these
    sync_error: str | None
    sync_waiting_s: int | None  # paused until Strava's rate limit resets
    rate_limit: RateLimitOut


class AddSegmentsRequest(BaseModel):
    links: str = Field(max_length=20_000)  # one or more links or segment numbers


class FailedLink(BaseModel):
    link: str
    reason: str


class AddResult(BaseModel):
    added: list[str]  # segment names
    duplicates: list[str]  # names of segments already in the collection
    failed: list[FailedLink]
