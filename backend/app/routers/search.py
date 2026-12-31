from typing import Annotated

import httpx
from fastapi import APIRouter, Depends
from sqlmodel import Session

from app import strava
from app.config import Settings, get_settings
from app.db import get_session
from app.schemas import SearchRequest, SearchResponse
from app.search import search as run_search

router = APIRouter(tags=["search"])


@router.post("/search")
async def search(
    request: SearchRequest,
    session: Annotated[Session, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> SearchResponse:
    """Segments starting inside the circle that pass the filters.

    Strava data is cached: searching the same area again is fast and nearly free. If the
    rate limit is reached, the answer is partial (complete = false): search again after
    the reset to continue."""
    token = await strava.valid_access_token(session, settings)
    async with httpx.AsyncClient() as http:
        api = strava.StravaApi(http, token)
        return await run_search(session, api, request, strava.limiter.status)
