"""Find library segments in a circle, fetch their details (KOM, my PR), filter."""

import asyncio
from collections.abc import Awaitable, Callable
from datetime import timedelta
from typing import Any, Protocol

from sqlmodel import Session, col, func, select

from app.geo import Circle, haversine_m
from app.models import RUN, Segment, utcnow
from app.schemas import SearchFilters, SearchRequest, SearchResponse, SegmentOut
from app.strava import NotFound

DETAILS_TTL = timedelta(days=7)  # KOMs and my PRs change
CONCURRENCY = 5


class Api(Protocol):
    calls: int

    async def segment(self, segment_id: int) -> dict[str, Any] | None: ...


async def search(
    session: Session, api: Api, request: SearchRequest, rate_status: Callable[[], dict]
) -> SearchResponse:
    circle = Circle(request.lat, request.lng, request.radius_m)
    in_circle = segments_in(session, circle)
    candidates = [s for s in in_circle if matches_basic(s, request.filters)]
    details_pending = await fetch_details(session, api, candidates)

    results = []
    for seg in candidates:
        if seg.id in details_pending:
            if request.filters.needs_details():
                continue  # unknown KOM / PR: can't tell yet
        elif not matches_details(seg, request.filters):
            continue
        results.append(to_out(seg, circle))
    results.sort(key=lambda s: s.from_pin_m)

    return SearchResponse(
        segments=results,
        complete=not details_pending,
        details_pending=len(details_pending),
        in_area=len(in_circle),
        library_size=session.exec(select(func.count()).select_from(Segment)).one(),
        api_calls=api.calls,
        rate_limit=rate_status(),
    )


def segments_in(session: Session, circle: Circle) -> list[Segment]:
    south, west, north, east = circle.bbox()
    rows = session.exec(
        select(Segment).where(
            Segment.activity_type == RUN,
            col(Segment.start_lat).between(south, north),
            col(Segment.start_lng).between(west, east),
        )
    ).all()
    inside = [s for s in rows if circle.contains(s.start_lat, s.start_lng)]
    return sorted(
        inside, key=lambda s: haversine_m(circle.lat, circle.lng, s.start_lat, s.start_lng)
    )


# ---------------------------------------------------------------- details


async def fetch_details(session: Session, api: Api, segments: list[Segment]) -> set[int]:
    """Fetch missing or old details, closest segments first.

    Returns the ids still without details (rate limit reached)."""
    fresh_after = utcnow() - DETAILS_TTL
    stale = [
        s for s in segments if s.details_fetched_at is None or s.details_fetched_at < fresh_after
    ]

    async def fetch(seg: Segment) -> dict[str, Any] | None | NotFound:
        try:
            return await api.segment(seg.id)
        except NotFound as gone:  # deleted or made private
            return gone

    fetched = await gather_limited([lambda s=s: fetch(s) for s in stale])
    pending: set[int] = set()
    for seg, data in zip(stale, fetched, strict=True):
        if isinstance(data, NotFound):
            segments.remove(seg)
            session.delete(seg)
        elif data is None:
            if seg.details_fetched_at is None:
                pending.add(seg.id)  # else: old details are better than nothing
        else:
            apply_details(seg, data)
            session.add(seg)
    session.commit()
    return pending


def apply_details(seg: Segment, data: dict[str, Any]) -> None:
    seg.name = data.get("name") or seg.name
    seg.distance = data.get("distance") or seg.distance
    seg.avg_grade = data.get("average_grade", seg.avg_grade)
    seg.max_grade = data.get("maximum_grade")
    seg.total_elevation_gain = data.get("total_elevation_gain")
    seg.climb_category = data.get("climb_category", seg.climb_category)
    seg.hazardous = data.get("hazardous")
    seg.city = data.get("city")
    if polyline := (data.get("map") or {}).get("polyline"):
        seg.polyline = polyline
    xoms = data.get("xoms") or {}
    seg.kom_raw = xoms.get("kom")
    seg.kom_time = parse_duration(xoms.get("kom"))
    seg.qom_time = parse_duration(xoms.get("qom"))
    seg.overall_time = parse_duration(xoms.get("overall"))
    seg.effort_count = data.get("effort_count")
    seg.athlete_count = data.get("athlete_count")
    stats = data.get("athlete_segment_stats") or {}
    seg.pr_time = stats.get("pr_elapsed_time")
    seg.pr_date = stats.get("pr_date")
    seg.my_effort_count = stats.get("effort_count") or 0
    seg.details_fetched_at = utcnow()


def parse_duration(text: str | None) -> int | None:
    """Strava writes KOM times like "4:56", "1:02:03" or "56s"."""
    if not text:
        return None
    text = text.strip().lower().removesuffix("s")
    try:
        seconds = 0
        for part in text.split(":"):
            seconds = seconds * 60 + int(part)
    except ValueError:
        return None
    return seconds


# ---------------------------------------------------------------- filters


def elev_gain(seg: Segment) -> float:
    if seg.total_elevation_gain is not None:
        return seg.total_elevation_gain
    return max(seg.elev_difference, 0)


def kom_pace(seg: Segment) -> float | None:
    """Seconds per km."""
    if seg.kom_time is None or seg.distance <= 0:
        return None
    return seg.kom_time / seg.distance * 1000


def gap_pct(seg: Segment) -> float | None:
    if seg.pr_time is None or not seg.kom_time:
        return None
    return (seg.pr_time - seg.kom_time) / seg.kom_time * 100


def _within(value: float | None, low: float | None, high: float | None) -> bool:
    if low is None and high is None:
        return True
    if value is None:
        return False
    return (low is None or value >= low) and (high is None or value <= high)


def matches_basic(seg: Segment, f: SearchFilters) -> bool:
    """Filters that work without the segment details (no extra API call)."""
    if f.hide_hazardous and seg.hazardous:
        return False
    if f.climb_categories and seg.climb_category not in f.climb_categories:
        return False
    return (
        _within(seg.distance, f.min_distance_m, f.max_distance_m)
        and _within(seg.avg_grade, f.min_grade, f.max_grade)
        and _within(elev_gain(seg), f.min_elev_gain_m, f.max_elev_gain_m)
    )


def matches_details(seg: Segment, f: SearchFilters) -> bool:
    """Filters that need the segment details. Also re-checks the basic ones, which the
    details can change (e.g. hazardous is only known from the details)."""
    if not matches_basic(seg, f):
        return False
    if not _within(kom_pace(seg), f.min_kom_pace_s_per_km, f.max_kom_pace_s_per_km):
        return False
    done = (seg.my_effort_count or 0) > 0
    if f.run_status == "done" and not done:
        return False
    if f.run_status == "not_done" and done:
        return False
    if f.max_gap_pct is not None:
        gap = gap_pct(seg)
        if gap is None or gap > f.max_gap_pct:
            return False
    return True


def to_out(seg: Segment, circle: Circle) -> SegmentOut:
    return SegmentOut(
        id=seg.id,
        name=seg.name,
        city=seg.city,
        distance_m=seg.distance,
        avg_grade=seg.avg_grade,
        max_grade=seg.max_grade,
        elev_gain_m=elev_gain(seg),
        climb_category=seg.climb_category,
        hazardous=seg.hazardous,
        start_lat=seg.start_lat,
        start_lng=seg.start_lng,
        polyline=seg.polyline,
        from_pin_m=haversine_m(circle.lat, circle.lng, seg.start_lat, seg.start_lng),
        has_details=seg.details_fetched_at is not None,
        kom_time_s=seg.kom_time,
        kom_pace_s_per_km=kom_pace(seg),
        effort_count=seg.effort_count,
        athlete_count=seg.athlete_count,
        pr_time_s=seg.pr_time,
        pr_date=seg.pr_date,
        my_effort_count=seg.my_effort_count,
        gap_pct=gap_pct(seg),
    )


# ---------------------------------------------------------------- helpers


async def gather_limited[T](jobs: list[Callable[[], Awaitable[T]]]) -> list[T]:
    """Run the jobs, at most CONCURRENCY at a time, results in order."""
    semaphore = asyncio.Semaphore(CONCURRENCY)

    async def run(job: Callable[[], Awaitable[T]]) -> T:
        async with semaphore:
            return await job()

    return await asyncio.gather(*(run(job) for job in jobs))
