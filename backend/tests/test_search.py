import asyncio
from datetime import timedelta

import pytest
from conftest import PIN, FakeApi, details, summary

from app.geo import haversine_m
from app.library import upsert_summary
from app.models import Segment, utcnow
from app.schemas import SearchFilters, SearchRequest
from app.search import parse_duration, search
from app.strava import RateLimiter


def add(session, *summaries):
    for data in summaries:
        upsert_summary(session, data)
    session.commit()


def run(session, api, radius=2000, **filters):
    request = SearchRequest(
        lat=PIN[0], lng=PIN[1], radius_m=radius, filters=SearchFilters(**filters)
    )
    return asyncio.run(search(session, api, request, RateLimiter().status))


def test_parse_duration():
    assert parse_duration("4:56") == 296
    assert parse_duration("1:02:03") == 3723
    assert parse_duration("56s") == 56
    assert parse_duration(None) is None
    assert parse_duration("n/a") is None


def test_finds_library_segments_in_radius_with_details(session):
    add(session, summary(1, PIN[0] + 0.005), summary(2, PIN[0] + 0.05))  # 550 m, 5.5 km
    api = FakeApi()
    api.details[1] = details(1, kom="4:00", pr=300, efforts=3)
    result = run(session, api)
    assert [s.id for s in result.segments] == [1]
    seg = result.segments[0]
    assert seg.kom_time_s == 240
    assert seg.kom_pace_s_per_km == pytest.approx(240)
    assert seg.gap_pct == pytest.approx(25)
    assert seg.polyline == "detailed"
    assert result.complete and result.in_area == 1 and result.library_size == 2


def test_details_are_cached_then_refreshed(session):
    add(session, summary(1))
    api = FakeApi()
    api.details[1] = details(1, kom="5:00")
    run(session, api)
    calls = api.calls
    run(session, api)
    assert api.calls == calls  # cached

    seg = session.get(Segment, 1)
    seg.details_fetched_at = utcnow() - timedelta(days=30)
    session.commit()
    api.details[1] = details(1, kom="4:30")
    assert run(session, api).segments[0].kom_time_s == 270


def test_rate_limit_gives_partial_result(session):
    add(session, *(summary(i, PIN[0] + i * 0.001) for i in range(3)))
    api = FakeApi(budget=1)
    api.details = {i: details(i) for i in range(3)}
    first = run(session, api, radius=1000)
    assert not first.complete and first.details_pending == 2
    assert len(first.segments) == 3  # no detail filter: shown without KOM
    assert len(run(session, api, radius=1000, run_status="not_done").segments) == 1

    api.budget = 1000  # after the reset, searching again finishes the job
    again = run(session, api, radius=1000)
    assert again.complete and all(s.has_details for s in again.segments)


def test_filters(session):
    add(
        session,
        summary(1, distance=400.0),
        summary(2, PIN[0] + 0.001, distance=1500.0, average_grade=6.0),
        summary(3, PIN[0] + 0.002),
    )
    api = FakeApi()
    api.details = {
        1: details(1, kom="1:00", distance=400.0),  # 2:30 /km
        2: details(2, kom="7:30", distance=1500.0, pr=480, efforts=1, average_grade=6.0),
        3: details(3, kom="3:00", pr=360, efforts=2),  # 3:00 /km, gap 100%
    }

    def ids(**f):
        return [s.id for s in run(session, api, **f).segments]

    assert ids(min_distance_m=500) == [2, 3]
    assert ids(min_grade=5) == [2]
    assert ids(min_kom_pace_s_per_km=170) == [2, 3]  # KOM slower than 2:50 /km
    assert ids(run_status="not_done") == [1]
    assert ids(run_status="done") == [2, 3]
    assert ids(max_gap_pct=10) == [2]


def test_hazardous_hidden_by_default(session):
    add(session, summary(1))
    api = FakeApi()
    api.details[1] = details(1, hazardous=True)
    assert run(session, api).segments == []
    assert len(run(session, api, hide_hazardous=False).segments) == 1


def test_deleted_segment_is_dropped(session):
    add(session, summary(1))
    assert run(session, FakeApi()).segments == []  # details call -> 404
    assert session.get(Segment, 1) is None


def test_rate_limiter_windows():
    rate = RateLimiter(limit_15min=5, limit_day=100, reserve=1)
    t0 = 900 * 1000
    assert all(rate.try_acquire(t0) for _ in range(4))
    assert not rate.try_acquire(t0)
    assert rate.try_acquire(t0 + 900)  # next window
    assert not rate.try_acquire(t0 + 900, reserve=4)
    rate.update({"x-readratelimit-limit": "100,1000", "x-readratelimit-usage": "42,500"})
    assert rate.limit_15min == 100 and rate.used_15min == 42 and rate.used_day == 500


def test_haversine():
    assert haversine_m(45, 4, 46, 4) == pytest.approx(111_195, rel=1e-3)
