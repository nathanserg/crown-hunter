import asyncio

import pytest
from conftest import FakeApi, details

from app.errors import DomainError
from app.library import SyncProgress, add_segment, parse_segment_id, refresh_segments
from app.models import Segment


def test_parse_segment_id():
    assert parse_segment_id("https://www.strava.com/segments/5947945") == 5947945
    assert parse_segment_id("strava.com/segments/123?filter=overall") == 123
    assert parse_segment_id(" 42 ") == 42
    with pytest.raises(DomainError):
        parse_segment_id("https://strava.app.link/xyz")


def test_add_segment_by_link(session):
    api = FakeApi()
    api.details[7] = details(7, kom="3:20")
    seg = asyncio.run(add_segment(session, api, "https://www.strava.com/segments/7"))
    assert seg.kom_time == 200 and seg.details_fetched_at is not None

    api.details[8] = details(8, activity_type="Ride")
    with pytest.raises(DomainError, match="not a running segment"):
        asyncio.run(add_segment(session, api, "8"))
    with pytest.raises(DomainError):
        asyncio.run(add_segment(session, api, "9"))  # unknown


def test_sync_refreshes_times_and_resumes_after_rate_limit(session):
    api = FakeApi()
    for i in (1, 2, 3):
        api.details[i] = details(i, kom="5:00")
        asyncio.run(add_segment(session, api, str(i)))

    api.details = {1: details(1, kom="4:30", pr=310, efforts=1), 3: details(3, kom="4:00")}
    api.calls, api.budget = 0, 1
    progress = SyncProgress([1, 2, 99, 3])  # 2: gone from Strava, 99: removed by me
    assert not asyncio.run(refresh_segments(session, api, progress))
    assert progress.pending == [2, 99, 3]
    seg = session.get(Segment, 1)
    assert (seg.kom_time, seg.pr_time, seg.my_effort_count) == (270, 310, 1)

    api.budget = 1000
    assert asyncio.run(refresh_segments(session, api, progress))
    assert progress.missing == ["Seg 2"]
    assert session.get(Segment, 2).kom_time == 300  # kept as it was
    assert session.get(Segment, 3).kom_time == 240
