import pytest
from conftest import details

from app.models import SavedSegment, SegmentDetails
from app.segments import apply_details, list_segments, parse_duration
from app.strava import RateLimiter


def test_parse_duration():
    assert parse_duration("4:56") == 296
    assert parse_duration("1:02:03") == 3723
    assert parse_duration("56s") == 56
    assert parse_duration(None) is None
    assert parse_duration("n/a") is None


def test_lists_collection_last_added_first(session):
    for data in (details(1, kom="4:00", pr=300, efforts=3), details(2, kom=None)):
        session.add(SavedSegment(id=data["id"]))
        seg = SegmentDetails(id=data["id"])
        apply_details(seg, data)
        session.add(seg)
        session.commit()

    session.add(SavedSegment(id=3, gone=True))
    session.commit()

    result = list_segments(session)
    assert [(m.id, m.gone) for m in result.missing] == [(3, True)]
    second, first = result.segments
    assert (second.id, second.kom_time_s, second.gap_pct) == (2, None, None)
    assert first.id == 1 and first.kom_time_s == 240
    assert first.kom_pace_s_per_km == pytest.approx(240)
    assert first.gap_pct == pytest.approx(25)
    assert first.polyline == "detailed"
    assert first.updated_at.tzinfo is not None


def test_rate_limiter_windows():
    rate = RateLimiter(limit_15min=5, limit_day=100, reserve=1)
    t0 = 900 * 1000
    assert all(rate.try_acquire(t0) for _ in range(4))
    assert not rate.try_acquire(t0)
    assert rate.try_acquire(t0 + 900)  # next window
    assert not rate.try_acquire(t0 + 900, reserve=4)
    rate.update({"x-readratelimit-limit": "100,1000", "x-readratelimit-usage": "42,500"})
    assert rate.limit_15min == 100 and rate.used_15min == 42 and rate.used_day == 500
    assert rate.status(t0 + 900)["resets_in_s"] == 900
    rate.update({"x-readratelimit-usage": "42,1000"})  # day used up: wait for midnight UTC
    assert rate.status(t0 + 900)["resets_in_s"] == 86400 - (t0 + 900) % 86400
