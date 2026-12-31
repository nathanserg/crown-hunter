"""The segment library: Strava no longer lets personal apps search segments by area, so
CrownHunter collects them from my runs, my starred segments and links I paste."""

import asyncio
import logging
import re
import time
from datetime import datetime
from typing import Any, Protocol

import httpx
from sqlmodel import Session, col, func, select

from app.config import get_settings
from app.db import get_engine
from app.errors import DomainError
from app.models import RUN, Activity, Segment, SyncCursor, utcnow
from app.segments import apply_details
from app.strava import NotFound, StravaApi, current_token, limiter, valid_access_token

log = logging.getLogger(__name__)

RUN_SPORTS = {"Run", "TrailRun", "VirtualRun"}
PAGE_SIZE = 200  # Strava's maximum
SYNC_RESERVE = 25  # calls per 15 min left to searches while the sync runs
ACTIVITIES_CURSOR = "activities_after"


class Api(Protocol):
    calls: int

    async def segment(self, segment_id: int) -> dict[str, Any] | None: ...
    async def starred_segments(self, page: int, per_page: int) -> list[dict] | None: ...
    async def activities(self, after: int, page: int, per_page: int) -> list[dict] | None: ...
    async def activity(self, activity_id: int) -> dict[str, Any] | None: ...


# ---------------------------------------------------------------- storing segments


def upsert_summary(session: Session, data: dict[str, Any]) -> Segment | None:
    """Add a segment from a summary (activity effort, starred list...). Running only."""
    if data.get("activity_type") != RUN or not data.get("start_latlng"):
        return None
    seg = session.get(Segment, data["id"])
    if seg is None:
        high, low = data.get("elevation_high"), data.get("elevation_low")
        seg = Segment(
            id=data["id"],
            activity_type=RUN,
            name=data.get("name") or f"Segment {data['id']}",
            distance=data.get("distance") or 0,
            avg_grade=data.get("average_grade") or 0,
            elev_difference=max(high - low, 0) if high is not None and low is not None else 0,
            climb_category=data.get("climb_category") or 0,
            start_lat=data["start_latlng"][0],
            start_lng=data["start_latlng"][1],
            end_lat=data["end_latlng"][0],
            end_lng=data["end_latlng"][1],
            polyline=(data.get("map") or {}).get("polyline") or "",
            city=data.get("city"),
            hazardous=data.get("hazardous"),
        )
        session.add(seg)
    return seg


def parse_segment_id(link: str) -> int:
    """A segment link (https://www.strava.com/segments/123..., strava.app.link won't work)
    or just the number."""
    text = link.strip()
    if text.isdigit():
        return int(text)
    match = re.search(r"strava\.com/segments/(\d+)", text)
    if not match:
        raise DomainError("Paste a link like https://www.strava.com/segments/12345, or its number")
    return int(match.group(1))


async def add_segment(session: Session, api: Api, link: str) -> Segment:
    segment_id = parse_segment_id(link)
    try:
        data = await api.segment(segment_id)
    except NotFound:
        raise DomainError("Strava doesn't know this segment (or it is private)", 404) from None
    if data is None:
        raise DomainError("Strava's rate limit is reached: try again in a few minutes", 429)
    if data.get("activity_type") != RUN:
        raise DomainError(f"“{data.get('name')}” is not a running segment")
    seg = upsert_summary(session, data)
    assert seg is not None
    apply_details(seg, data)
    session.add(seg)
    session.commit()
    session.refresh(seg)
    return seg


# ---------------------------------------------------------------- sync steps
# Each returns True when finished, False when stopped by the rate limit (run it again later:
# the work already done is saved).


async def sync_starred(session: Session, api: Api) -> bool:
    starred_ids: set[int] = set()
    page = 1
    while True:
        found = await api.starred_segments(page, PAGE_SIZE)
        if found is None:
            return False
        for data in found:
            if seg := upsert_summary(session, data):
                seg.starred = True
                starred_ids.add(seg.id)
        if len(found) < PAGE_SIZE:
            break
        page += 1
    for seg in session.exec(select(Segment).where(col(Segment.starred))).all():
        if seg.id not in starred_ids:
            seg.starred = False  # unstarred on Strava
    session.commit()
    return True


async def sync_activity_list(session: Session, api: Api) -> bool:
    """Record new runs. Asking for activities "after" a date gives them oldest first; the
    cursor moves after each page, so an interrupted listing continues where it stopped."""
    cursor = session.get(SyncCursor, ACTIVITIES_CURSOR) or SyncCursor(
        name=ACTIVITIES_CURSOR, value=0
    )
    while True:
        found = await api.activities(cursor.value, 1, PAGE_SIZE)
        if found is None:
            return False
        for data in found:
            if data.get("sport_type") in RUN_SPORTS or data.get("type") == "Run":
                session.merge(
                    Activity(
                        id=data["id"],
                        name=data.get("name") or "",
                        sport_type=data.get("sport_type") or data.get("type") or "",
                        start_date=_parse_date(data["start_date"]),
                    )
                )
        if found:
            cursor.value = max(int(_parse_date(a["start_date"]).timestamp()) for a in found)
            session.add(cursor)
        session.commit()
        if len(found) < PAGE_SIZE:
            return True


async def import_activities(session: Session, api: Api, progress: "SyncProgress") -> bool:
    """Read the segment efforts of every run not imported yet, newest first."""
    pending = session.exec(
        select(Activity)
        .where(col(Activity.imported_at).is_(None))
        .order_by(col(Activity.start_date).desc())
    ).all()
    for activity in pending:
        try:
            data = await api.activity(activity.id)
        except NotFound:
            data = {}  # deleted since: nothing to import
        if data is None:
            return False
        for effort in data.get("segment_efforts") or []:
            upsert_summary(session, effort.get("segment") or {})
        activity.imported_at = utcnow()
        session.add(activity)
        session.commit()
        progress.activities_imported_now += 1
    return True


def _parse_date(text: str) -> datetime:
    return datetime.fromisoformat(text)


# ---------------------------------------------------------------- background sync


class SyncProgress:
    def __init__(self) -> None:
        self.running = False
        self.phase = ""
        self.error: str | None = None
        self.waiting_until: float | None = None  # paused by the rate limit
        self.activities_imported_now = 0


class Syncer:
    """Runs the sync in the background. When the rate limit is reached it waits for the next
    15-minute window and continues, so a first import of many runs can take hours."""

    def __init__(self) -> None:
        self.progress = SyncProgress()
        self._task: asyncio.Task | None = None

    def start(self) -> None:
        if self.progress.running:
            return
        self.progress = SyncProgress()
        self.progress.running = True
        self._task = asyncio.create_task(self._run())

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()

    async def _run(self) -> None:
        steps = [
            ("Starred segments", sync_starred),
            ("Listing runs", sync_activity_list),
            ("Reading runs", lambda s, a: import_activities(s, a, self.progress)),
        ]
        try:
            async with httpx.AsyncClient() as http:
                for phase, step in steps:
                    self.progress.phase = phase
                    while True:
                        with Session(get_engine()) as session:
                            token = await valid_access_token(session, get_settings())
                            api = StravaApi(http, token, reserve=SYNC_RESERVE)
                            if await step(session, api):
                                break
                        await self._wait_for_window()
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            log.exception("Library sync failed")
            self.progress.error = getattr(exc, "message", None) or str(exc)
        finally:
            self.progress.running = False
            self.progress.phase = ""
            self.progress.waiting_until = None

    async def _wait_for_window(self) -> None:
        delay = limiter.status()["resets_in_s"] + 5
        self.progress.waiting_until = time.time() + delay
        await asyncio.sleep(delay)
        self.progress.waiting_until = None


syncer = Syncer()


def resume_pending_sync() -> None:
    """At startup: finish an import that was interrupted (e.g. by a restart)."""
    with Session(get_engine()) as session:
        if current_token(session) is None:
            return
        pending = session.exec(
            select(func.count()).select_from(Activity).where(col(Activity.imported_at).is_(None))
        ).one()
    if pending:
        syncer.start()


def library_counts(session: Session) -> dict[str, int]:
    def count(*where) -> int:
        return session.exec(select(func.count()).select_from(Segment).where(*where)).one()

    def runs(*where) -> int:
        return session.exec(select(func.count()).select_from(Activity).where(*where)).one()

    return {
        "segments": count(Segment.activity_type == RUN),
        "with_details": count(
            Segment.activity_type == RUN, col(Segment.details_fetched_at).is_not(None)
        ),
        "starred": count(Segment.activity_type == RUN, col(Segment.starred)),
        "runs": runs(),
        "runs_imported": runs(col(Activity.imported_at).is_not(None)),
    }
