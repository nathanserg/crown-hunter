import pytest
from conftest import details, summary

from app.library import upsert_summary
from app.segments import apply_details, list_segments, parse_duration
from app.strava import RateLimiter


def test_parse_duration():
    assert parse_duration("4:56") == 296
    assert parse_duration("1:02:03") == 3723
    assert parse_duration("56s") == 56
    assert parse_duration(None) is None
    assert parse_duration("n/a") is None


def test_lists_whole_collection_last_added_first(session):
    first = upsert_summary(session, summary(1))
    apply_details(first, details(1, kom="4:00", pr=300, efforts=3))
    session.commit()
    upsert_summary(session, summary(2, lat=48.85))  # far away: still listed
    session.commit()

    unknown, seg = list_segments(session)
    assert (unknown.id, unknown.kom_time_s, unknown.gap_pct) == (2, None, None)
    assert seg.id == 1 and seg.kom_time_s == 240
    assert seg.kom_pace_s_per_km == pytest.approx(240)
    assert seg.gap_pct == pytest.approx(25)
    assert seg.polyline == "detailed"


def test_rate_limiter_windows():
    rate = RateLimiter(limit_15min=5, limit_day=100, reserve=1)
    t0 = 900 * 1000
    assert all(rate.try_acquire(t0) for _ in range(4))
    assert not rate.try_acquire(t0)
    assert rate.try_acquire(t0 + 900)  # next window
    assert not rate.try_acquire(t0 + 900, reserve=4)
    rate.update({"x-readratelimit-limit": "100,1000", "x-readratelimit-usage": "42,500"})
    assert rate.limit_15min == 100 and rate.used_15min == 42 and rate.used_day == 500
