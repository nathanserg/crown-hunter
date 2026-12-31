import asyncio

import pytest
from conftest import FakeApi, details, summary
from sqlmodel import select

from app.errors import DomainError
from app.library import (
    SyncProgress,
    add_segment,
    import_activities,
    library_counts,
    parse_segment_id,
    sync_activity_list,
    sync_starred,
)
from app.models import Activity, Segment


def activity(act_id: int, day: int, sport="Run") -> dict:
    return {
        "id": act_id,
        "name": f"Act {act_id}",
        "sport_type": sport,
        "type": sport,
        "start_date": f"2026-01-{day:02d}T08:00:00Z",
    }


def test_parse_segment_id():
    assert parse_segment_id("https://www.strava.com/segments/5947945") == 5947945
    assert parse_segment_id("strava.com/segments/123?filter=overall") == 123
    assert parse_segment_id(" 42 ") == 42
    with pytest.raises(DomainError):
        parse_segment_id("https://strava.app.link/xyz")


def test_starred_sync_adds_runs_only_and_unstars(session):
    api = FakeApi()
    api.starred = [summary(1), summary(2, activity_type="Ride")]
    assert asyncio.run(sync_starred(session, api))
    assert session.get(Segment, 1).starred and session.get(Segment, 2) is None

    api.starred = []
    asyncio.run(sync_starred(session, api))
    assert not session.get(Segment, 1).starred


def test_activity_sync_imports_segments_and_resumes(session, monkeypatch):
    monkeypatch.setattr("app.library.PAGE_SIZE", 2)
    api = FakeApi(budget=1)  # list one page, then rate limited
    api.activity_list = [activity(10, 1), activity(11, 2, "Ride"), activity(12, 3), activity(13, 4)]
    api.activity_details = {
        10: {"segment_efforts": [{"segment": summary(1)}, {"segment": summary(2)}]},
        12: {
            "segment_efforts": [
                {"segment": summary(2)},
                {"segment": summary(3, activity_type="Ride")},
            ]
        },
        13: {"segment_efforts": [{"segment": summary(4)}]},
    }
    assert not asyncio.run(sync_activity_list(session, api))
    assert [a.id for a in session.exec(select(Activity)).all()] == [10]  # the ride is skipped

    api.budget = 1000  # next window: continues after the last listed activity
    assert asyncio.run(sync_activity_list(session, api))
    assert sorted(a.id for a in session.exec(select(Activity)).all()) == [10, 12, 13]

    progress = SyncProgress()
    assert asyncio.run(import_activities(session, api, progress))
    assert sorted(s.id for s in session.exec(select(Segment)).all()) == [1, 2, 4]
    assert progress.activities_imported_now == 3
    counts = library_counts(session)
    assert counts["runs"] == counts["runs_imported"] == 3 and counts["segments"] == 3

    calls = api.calls
    assert asyncio.run(import_activities(session, api, progress))
    assert api.calls == calls  # nothing left to import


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
