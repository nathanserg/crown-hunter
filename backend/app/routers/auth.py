import secrets
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse
from sqlmodel import Session

from app import strava
from app.config import Settings, get_settings
from app.db import get_session
from app.errors import DomainError
from app.library import delete_strava_data, ids_to_refresh, syncer
from app.schemas import AuthStatus

router = APIRouter(prefix="/auth", tags=["auth"])

SessionDep = Annotated[Session, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_settings)]
STATE_COOKIE = "crown_oauth_state"


@router.get("/status")
def status(session: SessionDep, settings: SettingsDep) -> AuthStatus:
    token = strava.current_token(session)
    return AuthStatus(
        configured=settings.strava_configured,
        connected=token is not None,
        athlete_name=f"{token.firstname} {token.lastname}".strip() if token else None,
        redirect_uri=settings.redirect_uri,
        rate_limit=strava.limiter.status(),
    )


@router.get("/login")
def login(settings: SettingsDep) -> RedirectResponse:
    """Send the browser to Strava's consent page."""
    if not settings.strava_configured:
        raise DomainError("Set STRAVA_CLIENT_ID and STRAVA_CLIENT_SECRET in backend/.env first")
    state = secrets.token_urlsafe(16)
    response = RedirectResponse(strava.authorize_url(settings, state))
    response.set_cookie(STATE_COOKIE, state, max_age=600, httponly=True, samesite="lax")
    return response


@router.get("/callback")
async def callback(
    request: Request,
    session: SessionDep,
    settings: SettingsDep,
    code: str | None = None,
    state: str | None = None,
    scope: str = "",
    error: str | None = None,
) -> RedirectResponse:
    """Strava sends the browser back here after the consent page."""
    home = settings.app_url.rstrip("/") + "/"
    if error or not code:
        return RedirectResponse(f"{home}?auth_error={error or 'no_code'}")
    if not state or state != request.cookies.get(STATE_COOKIE):
        return RedirectResponse(f"{home}?auth_error=bad_state")
    if "activity:read_all" not in scope.split(","):
        # Without it Strava doesn't tell us my efforts on the segments
        return RedirectResponse(f"{home}?auth_error=missing_scope")
    await strava.exchange_code(session, settings, code, scope)
    await syncer.stop()
    delete_strava_data(session)  # it may come from another athlete
    syncer.start(ids_to_refresh(session, only_due=False))
    response = RedirectResponse(home)
    response.delete_cookie(STATE_COOKIE)
    return response


@router.post("/logout", status_code=204)
async def logout(session: SessionDep) -> None:
    """Disconnect, and delete all Strava data as its API policy asks."""
    await syncer.stop()
    delete_strava_data(session)
    token = strava.current_token(session)
    if token:
        session.delete(token)
        session.commit()
