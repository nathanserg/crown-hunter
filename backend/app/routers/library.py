import time
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends
from sqlmodel import Session

from app import strava
from app.config import Settings, get_settings
from app.db import get_session
from app.library import add_segment, library_counts, syncer
from app.schemas import AddSegmentRequest, LibraryStatus, SegmentOut
from app.segments import list_segments, to_out

router = APIRouter(prefix="/library", tags=["library"])

SessionDep = Annotated[Session, Depends(get_session)]


@router.get("")
def status(session: SessionDep) -> LibraryStatus:
    progress = syncer.progress
    return LibraryStatus(
        **library_counts(session),
        sync_running=progress.running,
        sync_phase=progress.phase,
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
    """Import new runs and starred segments, in the background (poll GET /library)."""
    await strava.valid_access_token(session, settings)  # fail now if not connected
    syncer.start()
    return status(session)


@router.get("/segments")
def segments(session: SessionDep) -> list[SegmentOut]:
    return list_segments(session)


@router.post("/segments")
async def add(
    body: AddSegmentRequest,
    session: SessionDep,
    settings: Annotated[Settings, Depends(get_settings)],
) -> SegmentOut:
    """Add one segment from its Strava link."""
    token = await strava.valid_access_token(session, settings)
    async with httpx.AsyncClient() as http:
        seg = await add_segment(session, strava.StravaApi(http, token), body.link)
    return to_out(seg)
