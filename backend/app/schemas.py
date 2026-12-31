from typing import Literal

from pydantic import BaseModel, Field


class SearchFilters(BaseModel):
    """Every bound is optional; None means no limit."""

    min_distance_m: float | None = None
    max_distance_m: float | None = None
    min_grade: float | None = None  # %
    max_grade: float | None = None
    min_elev_gain_m: float | None = None
    max_elev_gain_m: float | None = None
    climb_categories: list[int] | None = None  # 0 (none) .. 5 (HC); None or [] = all
    hide_hazardous: bool = True
    # The filters below need the segment details (one API call per segment)
    min_kom_pace_s_per_km: float | None = None  # KOM slower than this pace...
    max_kom_pace_s_per_km: float | None = None  # ...or faster than this one
    run_status: Literal["any", "done", "not_done"] = "any"
    max_gap_pct: float | None = None  # my PR at most X% slower than the KOM

    def needs_details(self) -> bool:
        return (
            self.min_kom_pace_s_per_km is not None
            or self.max_kom_pace_s_per_km is not None
            or self.run_status != "any"
            or self.max_gap_pct is not None
        )


class SearchRequest(BaseModel):
    lat: float = Field(ge=-85, le=85)
    lng: float = Field(ge=-180, le=180)
    radius_m: float = Field(gt=0, le=10_000)
    filters: SearchFilters = SearchFilters()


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
    start_lat: float
    start_lng: float
    polyline: str
    from_pin_m: float
    has_details: bool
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


class SearchResponse(BaseModel):
    segments: list[SegmentOut]
    complete: bool  # False: the rate limit stopped the search, search again later
    details_pending: int  # segments whose KOM / PR is not known yet
    in_area: int  # library segments in the circle, before filters
    library_size: int
    api_calls: int
    rate_limit: RateLimitOut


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
