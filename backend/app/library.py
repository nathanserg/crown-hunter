"""My segment collection: I paste links to Strava segments, and a sync refreshes their KOM
and my times (one API call per segment)."""

import asyncio
import logging
import re
import time
from typing import Any, Protocol

import httpx
from sqlmodel import Session, col, select

from app.config import get_settings
from app.db import get_engine
from app.errors import DomainError, NotConnected
from app.models import Segment
from app.schemas import AddResult, FailedLink
from app.segments import apply_details
from app.strava import NotFound, StravaApi, limiter, valid_access_token

log = logging.getLogger(__name__)

RUN = "Run"  # Strava's activity_type for running segments
SYNC_RESERVE = 10  # calls the sync leaves free in each window, to add segments meanwhile


class Api(Protocol):
    async def segment(self, segment_id: int) -> dict[str, Any] | None: ...


# ---------------------------------------------------------------- adding segments


def parse_segment_id(link: str) -> int:
    """A segment link (https://www.strava.com/segments/123...) or just the number."""
    if re.fullmatch(r"[0-9]{1,18}", link):
        return int(link)
    if "strava.app.link" in link:
        raise DomainError("short links don't work: open it and copy the strava.com address")
    match = re.search(r"strava\.com/segments/([0-9]{1,18})(?![0-9])", link)
    if not match:
        raise DomainError("not a segment link like https://www.strava.com/segments/12345")
    return int(match.group(1))


async def add_segments(session: Session, api: Api, text: str) -> AddResult:
    """Add every segment linked in the text (links separated by spaces, commas or new lines).
    One bad link doesn't stop the others."""
    result = AddResult(added=[], duplicates=[], failed=[])
    for link in dict.fromkeys(re.split(r"[\s,;]+", text.strip())):
        if not link:
            continue
        try:
            segment_id = parse_segment_id(link)
            if known := session.get(Segment, segment_id):
                if known.name not in result.added:
                    result.duplicates.append(known.name)
                continue
            seg = await _fetch_new(api, segment_id)
        except NotConnected:
            raise  # no link would work
        except DomainError as exc:
            result.failed.append(FailedLink(link=link, reason=exc.message))
            continue
        session.add(seg)
        session.commit()
        result.added.append(seg.name)
    return result


async def _fetch_new(api: Api, segment_id: int) -> Segment:
    try:
        data = await api.segment(segment_id)
    except NotFound:
        raise DomainError("Strava doesn't know this segment, or it is private") from None
    if data is None:
        minutes = limiter.status()["resets_in_s"] // 60 + 1
        raise DomainError(f"Strava's rate limit is reached, try again in {minutes} min")
    if data.get("activity_type") != RUN:
        raise DomainError(f"“{data.get('name')}” is not a running segment")
    seg = Segment(id=segment_id)
    apply_details(seg, data)
    return seg


# ---------------------------------------------------------------- background sync


class SyncProgress:
    def __init__(self, pending: list[int] | None = None) -> None:
        self.pending = pending or []  # segment ids still to refresh
        self.total = len(self.pending)
        self.running = False
        self.error: str | None = None
        self.missing: list[str] = []  # names of segments Strava no longer gives us
        self.waiting_until: float | None = None  # paused by the rate limit


async def refresh_segments(session: Session, api: Api, progress: SyncProgress) -> bool:
    """Refresh the pending segments. False when stopped by the rate limit: call it again
    later to continue."""
    while progress.pending:
        segment_id = progress.pending[0]
        try:
            data = await api.segment(segment_id)
        except NotFound:
            data = {}
        if data is None:
            return False
        progress.pending.pop(0)
        seg = session.get(Segment, segment_id)
        if seg is None:
            continue  # removed from the collection meanwhile
        if data:
            apply_details(seg, data)
            session.add(seg)
            session.commit()
        else:
            progress.missing.append(seg.name)  # deleted or private: keep what we have
    return True


class Syncer:
    """Runs the sync in the background. When the rate limit is reached it waits for the
    reset and continues."""

    def __init__(self) -> None:
        self.progress = SyncProgress()
        self._task: asyncio.Task | None = None

    def start(self, session: Session) -> None:
        if self.progress.running:
            return
        # Oldest data first, in case the sync is interrupted
        ids = session.exec(select(Segment.id).order_by(col(Segment.details_fetched_at))).all()
        self.progress = SyncProgress(list(ids))
        self.progress.running = True
        self._task = asyncio.create_task(self._run(self.progress))

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()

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
