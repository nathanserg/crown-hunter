import time
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends
from sqlmodel import Session

from app import strava
from app.config import Settings, get_settings
from app.db import get_session
from app.library import (
    add_segments,
    delete_expired,
    ids_to_refresh,
    remove_segment,
    syncer,
    update_ticks,
)
from app.schemas import AddResult, AddSegmentsRequest, LibraryStatus, SegmentList, Ticks
from app.segments import list_segments

router = APIRouter(prefix="/library", tags=["library"])

SessionDep = Annotated[Session, Depends(get_session)]


@router.get("")
def status() -> LibraryStatus:
    progress = syncer.progress
    return LibraryStatus(
        sync_running=progress.running,
        sync_done=progress.total - len(progress.pending),
        sync_total=progress.total,
        sync_error=progress.error,
        sync_waiting_s=(
            max(int(progress.waiting_until - time.time()), 0) if progress.waiting_until else None
        ),
        rate_limit=strava.limiter.status(),
    )


@router.post("/sync")
async def sync(
    session: SessionDep, settings: Annotated[Settings, Depends(get_settings)]
) -> LibraryStatus:
    """Refresh the KOM and my times on every segment, in the background (poll GET /library)."""
    await strava.valid_access_token(session, settings)  # fail now if not connected
    syncer.start(ids_to_refresh(session, only_due=False))
    return status()


@router.get("/segments")
def segments(session: SessionDep) -> SegmentList:
    delete_expired(session)  # never show data past its 7 days
    return list_segments(session)


@router.post("/segments")
async def add(
    body: AddSegmentsRequest,
    session: SessionDep,
    settings: Annotated[Settings, Depends(get_settings)],
) -> AddResult:
    """Add segments from their Strava links."""
    token = await strava.valid_access_token(session, settings)
    async with httpx.AsyncClient() as http:
        return await add_segments(session, strava.StravaApi(http, token), body.links)


@router.patch("/segments/{segment_id}", status_code=204)
def tick(segment_id: int, ticks: Ticks, session: SessionDep) -> None:
    """Save my ticks on a segment."""
    update_ticks(session, segment_id, ticks)


@router.delete("/segments/{segment_id}", status_code=204)
def remove(segment_id: int, session: SessionDep) -> None:
    """Remove a segment from the collection (nothing changes on Strava)."""
    remove_segment(session, segment_id)
