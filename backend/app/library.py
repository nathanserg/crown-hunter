"""My segment collection: I paste links to Strava segments, and a sync refreshes their KOM
and my times (two API calls per segment).

Strava's API policy lets us cache its data for 7 days at most, so only the segment numbers
and my ticks are kept for good. The rest is refreshed before it expires, or deleted."""

import asyncio
import logging
import re
import time
from datetime import timedelta
from typing import Any, Protocol

import httpx
from sqlmodel import Session, col, delete, or_, select, update

from app.config import get_settings
from app.db import get_engine
from app.errors import DomainError, Forbidden, NotConnected
from app.models import SavedSegment, SegmentDetails, utcnow
from app.schemas import AddResult, FailedLink, Ticks
from app.segments import apply_details, read_profile
from app.strava import NotFound, StravaApi, current_token, limiter, valid_access_token

log = logging.getLogger(__name__)

RUN = "Run"  # Strava's activity_type for running segments
SYNC_RESERVE = 10  # calls the sync leaves free in each window, to add segments meanwhile

CHECK_EVERY = timedelta(hours=1)
REFRESH_AFTER = timedelta(days=6)  # leaves a day to retry if Strava can't be reached
EXPIRE_AFTER = timedelta(days=7) - CHECK_EVERY  # deleted at the latest by the next check


class Api(Protocol):
    async def segment(self, segment_id: int) -> dict[str, Any] | None: ...
    async def streams(self, segment_id: int) -> dict[str, Any] | list | None: ...


# ---------------------------------------------------------------- adding segments


def parse_segment_id(link: str) -> int:
    """A segment link (https://www.strava.com/segments/123...) or just the number."""
    if re.fullmatch(r"[0-9]{1,18}", link):
        return int(link)
    if "strava.app.link" in link:
        raise DomainError("short links don't work: open it and copy the strava.com address")
    match = re.search(r"strava\.com/(?:[a-zA-Z-]+/)?segments/([0-9]{1,18})(?![0-9])", link)
    if not match:
        raise DomainError("not a segment link like https://www.strava.com/segments/12345")
    return int(match.group(1))


def parse_ticks(link: str) -> dict[str, bool]:
    """Copy my links writes my ticks at the end: .../segments/123#all_out+trail"""
    ticks = link.partition("#")[2].split("+")
    return {name: name in ticks for name in Ticks.model_fields}


async def add_segments(session: Session, api: Api, text: str) -> AddResult:
    """Add every segment linked in the text (links separated by spaces, commas or new lines).
    One bad link doesn't stop the others."""
    result = AddResult(added=[], duplicates=[], failed=[])
    for link in dict.fromkeys(re.split(r"[\s,;]+", text.strip())):
        if not link:
            continue
        try:
            segment_id = parse_segment_id(link)
            if session.get(SavedSegment, segment_id):
                known = session.get(SegmentDetails, segment_id)
                name = known.name if known else f"Segment {segment_id}"
                if name not in result.added:
                    result.duplicates.append(name)
                continue
            seg = await _fetch_new(api, segment_id)
        except NotConnected:
            raise  # no link would work
        except DomainError as exc:
            result.failed.append(FailedLink(link=link, reason=exc.message))
            continue
        session.add(SavedSegment(id=segment_id, **parse_ticks(link)))
        session.add(seg)
        session.commit()
        result.added.append(seg.name)
    return result


async def _fetch_new(api: Api, segment_id: int) -> SegmentDetails:
    try:
        data = await fetch(api, segment_id)
    except NotFound:
        raise DomainError("Strava doesn't know this segment, or it is private") from None
    if data is None:
        minutes = limiter.status()["resets_in_s"] // 60 + 1
        raise DomainError(f"Strava's rate limit is reached, try again in {minutes} min")
    if data.get("activity_type") != RUN:
        raise DomainError(f"“{data.get('name')}” is not a running segment")
    seg = SegmentDetails(id=segment_id)
    apply_details(seg, data)
    return seg


async def fetch(api: Api, segment_id: int) -> dict[str, Any] | None:
    """A segment with its elevation "profile" (two calls). None: rate limit reached."""
    data = await api.segment(segment_id)
    if data is None or data.get("activity_type") != RUN:
        return data
    try:
        streams = await api.streams(segment_id)
    except (NotFound, Forbidden):
        return data  # the totals are enough for an estimate
    if streams is None:
        return None
    return {**data, "profile": read_profile(streams)}


def update_ticks(session: Session, segment_id: int, ticks: Ticks) -> None:
    saved = session.get(SavedSegment, segment_id)
    if saved is None:
        raise DomainError("This segment is not in your list any more", 404)
    saved.sqlmodel_update(ticks.model_dump(exclude_none=True))
    session.add(saved)
    session.commit()


def remove_segment(session: Session, segment_id: int) -> None:
    session.exec(delete(SavedSegment).where(col(SavedSegment.id) == segment_id))
    session.exec(delete(SegmentDetails).where(col(SegmentDetails.id) == segment_id))
    session.commit()


# ---------------------------------------------------------------- 7-day cache


def delete_expired(session: Session) -> None:
    too_old = utcnow() - EXPIRE_AFTER
    session.exec(delete(SegmentDetails).where(col(SegmentDetails.fetched_at) < too_old))
    session.commit()


def delete_strava_data(session: Session) -> None:
    """Forget everything Strava told us (when I disconnect). My list of segments stays."""
    session.exec(delete(SegmentDetails))
    session.exec(update(SavedSegment).values(gone=False))
    session.commit()


def ids_to_refresh(session: Session, only_due: bool) -> list[int]:
    """Segments without data first, then the oldest data, in case the sync is interrupted.
    only_due: skip data that is still recent, and segments that are gone from Strava."""
    query = (
        select(SavedSegment.id)
        .join(SegmentDetails, col(SegmentDetails.id) == SavedSegment.id, isouter=True)
        .order_by(col(SegmentDetails.fetched_at))  # SQLite sorts NULL first
    )
    if only_due:
        never = col(SegmentDetails.id).is_(None) & col(SavedSegment.gone).is_(False)
        old = col(SegmentDetails.fetched_at) < utcnow() - REFRESH_AFTER
        query = query.where(or_(never, old))
    return list(session.exec(query).all())


# ---------------------------------------------------------------- background sync


class SyncProgress:
    def __init__(self, pending: list[int] | None = None) -> None:
        self.pending = pending or []  # segment ids still to refresh
        self.total = len(self.pending)
        self.running = False
        self.error: str | None = None
        self.waiting_until: float | None = None  # paused by the rate limit


async def refresh_segments(session: Session, api: Api, progress: SyncProgress) -> bool:
    """Refresh the pending segments. False when stopped by the rate limit: call it again
    later to continue."""
    while progress.pending:
        segment_id = progress.pending[0]
        try:
            data = await fetch(api, segment_id)
        except NotFound:
            data = {}
        if data is None:
            return False
        progress.pending.pop(0)
        saved = session.get(SavedSegment, segment_id)
        if saved is None:
            continue  # removed from the collection meanwhile
        seg = session.get(SegmentDetails, segment_id)
        saved.gone = not data
        session.add(saved)
        if data:
            seg = seg or SegmentDetails(id=segment_id)
            apply_details(seg, data)
            session.add(seg)
        elif seg:
            session.delete(seg)  # the policy: gone from Strava, gone from here
        session.commit()
    return True


class Syncer:
    """Runs the sync in the background. When the rate limit is reached it waits for the
    reset and continues."""

    def __init__(self) -> None:
        self.progress = SyncProgress()
        self._task: asyncio.Task | None = None

    def start(self, segment_ids: list[int]) -> None:
        if self.progress.running or not segment_ids:
            return
        self.progress = SyncProgress(segment_ids)
        self.progress.running = True
        self._task = asyncio.create_task(self._run(self.progress))

    async def stop(self) -> None:
        """Returns once the sync can't write anything any more."""
        if self._task:
            self._task.cancel()
            await asyncio.wait([self._task])
            self._task = None
        self.progress = SyncProgress()

    async def _run(self, progress: SyncProgress) -> None:
        try:
            async with httpx.AsyncClient() as http:
                while True:
                    with Session(get_engine()) as session:
                        token = await valid_access_token(session, get_settings())
                        api = StravaApi(http, token, reserve=SYNC_RESERVE)
                        if await refresh_segments(session, api, progress):
                            break
                    delay = limiter.status(reserve=SYNC_RESERVE)["resets_in_s"] + 5
                    progress.waiting_until = time.time() + delay
                    await asyncio.sleep(delay)
                    progress.waiting_until = None
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            log.exception("Sync failed")
            progress.error = getattr(exc, "message", None) or str(exc)
        finally:
            progress.running = False
            progress.waiting_until = None


syncer = Syncer()


async def keep_fresh() -> None:
    """Runs as long as the backend does: refresh data before it expires, delete it if that
    didn't work (or if the app was off for a week)."""
    while True:
        try:
            with Session(get_engine()) as session:
                delete_expired(session)
                if current_token(session):
                    syncer.start(ids_to_refresh(session, only_due=True))
        except Exception:
            log.exception("Checking the age of the Strava data failed")
        await asyncio.sleep(CHECK_EVERY.total_seconds())
