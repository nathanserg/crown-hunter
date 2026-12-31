import asyncio
from datetime import timedelta

import pytest
from conftest import FakeApi, details
from sqlalchemy import text
from sqlmodel import Session, select

from app.db import init_db, make_engine
from app.errors import DomainError
from app.library import (
    SyncProgress,
    add_segments,
    delete_expired,
    delete_strava_data,
    ids_to_refresh,
    parse_segment_id,
    refresh_segments,
    remove_segment,
    update_ticks,
)
from app.models import SavedSegment, SegmentDetails, utcnow
from app.schemas import Ticks


def test_parse_segment_id():
    assert parse_segment_id("https://www.strava.com/segments/5947945") == 5947945
    assert parse_segment_id("strava.com/segments/123?filter=overall") == 123
    assert parse_segment_id("https://www.strava.com/fr/segments/123") == 123
    assert parse_segment_id("42") == 42
    with pytest.raises(DomainError):
        parse_segment_id("https://strava.app.link/xyz")


def test_add_several_links(session):
    api = FakeApi()
    api.details = {7: details(7, kom="3:20"), 8: details(8, activity_type="Ride"), 10: details(10)}
    text = """https://www.strava.com/segments/7, https://www.strava.com/segments/7?x=1
        strava.com/segments/8 9 hello 10"""
    result = asyncio.run(add_segments(session, api, text))
    assert result.added == ["Seg 7", "Seg 10"] and result.duplicates == []
    assert [f.link for f in result.failed] == ["strava.com/segments/8", "9", "hello"]
    assert session.get(SegmentDetails, 7).kom_time == 200

    calls = api.calls
    assert asyncio.run(add_segments(session, api, "7")).duplicates == ["Seg 7"]
    assert api.calls == calls  # already known: no Strava call


def test_add_stops_at_rate_limit_but_keeps_what_was_added(session):
    api = FakeApi(budget=3)  # segment 1, and half of segment 2
    api.details = {1: details(1), 2: details(2)}
    result = asyncio.run(add_segments(session, api, "1 2"))
    assert result.added == ["Seg 1"]
    assert result.failed[0].link == "2" and "rate limit" in result.failed[0].reason


def test_sync_refreshes_times_and_resumes_after_rate_limit(session):
    api = FakeApi()
    for i in (1, 2, 3):
        api.details[i] = details(i, kom="5:00")
        asyncio.run(add_segments(session, api, str(i)))

    api.details = {1: details(1, kom="4:30", pr=310, efforts=1), 3: details(3, kom="4:00")}
    api.calls, api.budget = 0, 2  # two calls each
    progress = SyncProgress([1, 2, 99, 3])  # 2: gone from Strava, 99: removed by me
    assert not asyncio.run(refresh_segments(session, api, progress))
    assert progress.pending == [2, 99, 3]
    seg = session.get(SegmentDetails, 1)
    assert (seg.kom_time, seg.pr_time, seg.my_effort_count) == (270, 310, 1)

    api.budget = 1000
    assert asyncio.run(refresh_segments(session, api, progress))
    assert session.get(SegmentDetails, 2) is None and session.get(SavedSegment, 2).gone
    assert session.get(SegmentDetails, 99) is None
    assert session.get(SegmentDetails, 3).kom_time == 240

    api.details[2] = details(2)  # public again
    assert asyncio.run(refresh_segments(session, api, SyncProgress([2])))
    assert session.get(SegmentDetails, 2) and not session.get(SavedSegment, 2).gone


def add_with_age(session, segment_id, **age):
    session.add(SavedSegment(id=segment_id))
    session.add(SegmentDetails(id=segment_id, fetched_at=utcnow() - timedelta(**age)))
    session.commit()


def test_data_is_refreshed_then_deleted_before_7_days(session):
    add_with_age(session, 1, days=1)
    add_with_age(session, 2, days=6, hours=1)
    add_with_age(session, 3, days=6, hours=23, minutes=30)
    session.add(SavedSegment(id=4))
    session.add(SavedSegment(id=5, gone=True))
    session.commit()
    assert ids_to_refresh(session, only_due=True) == [4, 3, 2]
    assert sorted(ids_to_refresh(session, only_due=False)) == [1, 2, 3, 4, 5]

    delete_expired(session)
    assert [s.id for s in session.exec(select(SegmentDetails))] == [1, 2]
    assert len(session.exec(select(SavedSegment)).all()) == 5  # my list stays


def test_disconnecting_deletes_strava_data_only(session):
    add_with_age(session, 1, days=1)
    session.add(SavedSegment(id=2, gone=True))
    session.commit()
    delete_strava_data(session)
    assert session.exec(select(SegmentDetails)).all() == []
    assert [(s.id, s.gone) for s in session.exec(select(SavedSegment))] == [(1, False), (2, False)]


def test_remove_segment(session):
    add_with_age(session, 1, days=1)
    remove_segment(session, 1)
    assert session.get(SavedSegment, 1) is None and session.get(SegmentDetails, 1) is None


def test_old_database_keeps_the_list(tmp_path):
    engine = make_engine(f"sqlite:///{(tmp_path / 'old.db').as_posix()}")
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE segment (id INTEGER, added_at DATETIME, name TEXT)"))
        connection.execute(
            text("INSERT INTO segment VALUES (7, '2026-12-31 21:40:00.000000', 'x')")
        )
    init_db(engine)
    init_db(engine)  # nothing left to do
    with Session(engine) as session:
        assert [s.id for s in session.exec(select(SavedSegment))] == [7]
        assert ids_to_refresh(session, only_due=True) == [7]
    engine.dispose()


def test_profile_gives_the_flat_distance(session):
    api = FakeApi()
    api.details = {i: details(i, average_grade=0, total_elevation_gain=0) for i in (1, 2, 3)}
    hill = {"distance": [0, 500, 1000], "altitude": [0, 50, 0]}
    api.profiles[1] = {name: {"data": data} for name, data in hill.items()}
    api.profiles[2] = [{"type": name, "data": data} for name, data in hill.items()]
    asyncio.run(add_segments(session, api, "1 2 3"))
    one, two, no_profile = (session.get(SegmentDetails, i).flat_distance for i in (1, 2, 3))
    assert one == two > 1100
    assert no_profile == 1000


def test_ticks_are_saved_and_copied_with_the_link(session):
    api = FakeApi()
    api.details = {1: details(1), 2: details(2)}
    asyncio.run(add_segments(session, api, "strava.com/segments/1#all_out+trail 2"))
    one, two = session.get(SavedSegment, 1), session.get(SavedSegment, 2)
    assert (one.all_out, one.trail, one.technical) == (True, True, False)
    assert not two.all_out
    update_ticks(session, 1, Ticks(trail=False))
    assert one.all_out and not one.trail
    with pytest.raises(DomainError):
        update_ticks(session, 3, Ticks(trail=True))


def test_database_without_ticks_is_upgraded(tmp_path):
    engine = make_engine(f"sqlite:///{(tmp_path / 'old.db').as_posix()}")
    init_db(engine)
    with Session(engine) as session:
        add_with_age(session, 1, days=1)
    with engine.begin() as connection:
        for name in ("all_out", "trail", "technical"):
            connection.execute(text(f"ALTER TABLE savedsegment DROP COLUMN {name}"))
        connection.execute(text("ALTER TABLE segmentdetails DROP COLUMN flat_distance"))
    init_db(engine)
    with Session(engine) as session:
        assert not session.get(SavedSegment, 1).all_out
        assert ids_to_refresh(session, only_due=True) == [1]
        update_ticks(session, 1, Ticks(all_out=True))
    init_db(engine)
    with Session(engine) as session:
        assert session.get(SavedSegment, 1).all_out
    engine.dispose()
