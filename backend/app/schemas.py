from pydantic import BaseModel


class SegmentOut(BaseModel):
    id: int
    name: str
    city: str | None
    distance_m: float
    avg_grade: float
    max_grade: float | None
    elev_gain_m: float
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
    gap_pct: float | None  # (my PR - KOM) / KOM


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
    segments: int  # running segments in the library
    with_details: int  # ...whose KOM / PR are known
    starred: int
    runs: int  # my runs found on Strava
    runs_imported: int  # ...whose segments are in the library
    sync_running: bool
    sync_phase: str
    sync_error: str | None
    sync_waiting_s: int | None  # paused until Strava's rate limit resets
    rate_limit: RateLimitOut


class AddSegmentRequest(BaseModel):
    link: str  # https://www.strava.com/segments/123 or 123
