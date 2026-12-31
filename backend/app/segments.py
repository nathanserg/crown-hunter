"""Reading Strava's segment details and presenting the collection."""

from datetime import UTC
from typing import Any

from sqlmodel import Session, col, select

from app import analysis, predictor
from app.models import SavedSegment, SegmentDetails, utcnow
from app.predictor import Effort
from app.schemas import MissingSegment, SegmentList, SegmentOut


def list_segments(session: Session) -> SegmentList:
    """The whole collection, last added first."""
    rows = session.exec(
        select(SavedSegment, SegmentDetails)
        .join(SegmentDetails, col(SegmentDetails.id) == SavedSegment.id, isouter=True)
        .order_by(col(SavedSegment.added_at).desc())
    ).all()
    known = [(saved, details) for saved, details in rows if details]
    references = analysis.references(known)
    efforts = list(references.values())
    return SegmentList(
        accuracy=analysis.accuracy(references),
        segments=[to_out(saved, details, efforts) for saved, details in known],
        missing=[MissingSegment(**s.model_dump()) for s, details in rows if not details],
    )


def apply_details(seg: SegmentDetails, data: dict[str, Any]) -> None:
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
    seg.flat_distance = flat_distance(seg, data.get("profile"))
    seg.fetched_at = utcnow()


def flat_distance(seg: SegmentDetails, profile: tuple[list, list] | None) -> float:
    """From the elevation profile, else estimated from the totals."""
    if profile:
        try:
            return predictor.flat_distance_from_profile(*profile, seg.distance)
        except ValueError:
            pass
    net = seg.avg_grade / 100 * seg.distance
    gain = max(seg.total_elevation_gain or 0, net, 0)
    return predictor.flat_distance(seg.distance, gain, gain - net)


def read_profile(streams: dict[str, Any] | list) -> tuple[list, list] | None:
    """(distances, altitudes). Strava documents an object keyed by type but shows a list."""
    if isinstance(streams, list):
        streams = {s["type"]: s for s in streams}
    try:
        return streams["distance"]["data"], streams["altitude"]["data"]
    except KeyError:
        return None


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


def kom_pace(seg: SegmentDetails) -> float | None:
    """Seconds per km."""
    if seg.kom_time is None or seg.distance <= 0:
        return None
    return seg.kom_time / seg.distance * 1000


def gap_pct(seg: SegmentDetails) -> float | None:
    if seg.pr_time is None or not seg.kom_time:
        return None
    return (seg.pr_time - seg.kom_time) / seg.kom_time * 100


def to_out(saved: SavedSegment, seg: SegmentDetails, efforts: list[Effort]) -> SegmentOut:
    return SegmentOut(
        id=seg.id,
        all_out=saved.all_out,
        trail=saved.trail,
        technical=saved.technical,
        name=seg.name,
        city=seg.city,
        distance_m=seg.distance,
        avg_grade=seg.avg_grade,
        max_grade=seg.max_grade,
        elev_gain_m=seg.total_elevation_gain,
        climb_category=seg.climb_category,
        hazardous=seg.hazardous,
        polyline=seg.polyline,
        kom_time_s=seg.kom_time,
        kom_pace_s_per_km=kom_pace(seg),
        effort_count=seg.effort_count,
        athlete_count=seg.athlete_count,
        pr_time_s=seg.pr_time,
        pr_date=seg.pr_date,
        my_effort_count=seg.my_effort_count,
        updated_at=seg.fetched_at.replace(tzinfo=UTC),  # SQLite drops the timezone
        gap_pct=gap_pct(seg),
        prediction=analysis.predict(saved, seg, efforts),
    )
