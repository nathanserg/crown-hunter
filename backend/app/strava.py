"""Talking to Strava: OAuth tokens, rate limits and the two API calls we use."""

import time
from collections.abc import Mapping
from typing import Any
from urllib.parse import urlencode

import httpx
from sqlmodel import Session, select

from app.config import Settings
from app.errors import DomainError, NotConnected
from app.models import StravaToken

STRAVA_URL = "https://www.strava.com"
API_URL = f"{STRAVA_URL}/api/v3"
# read_all: private segments; activity:read_all: my efforts, including private activities
SCOPE = "read,read_all,activity:read_all"
TIMEOUT = httpx.Timeout(20.0)


# ---------------------------------------------------------------- rate limits


class RateLimiter:
    """Keeps track of Strava's read limits (per 15 minutes and per day).

    Strava's windows reset at :00, :15, :30, :45 and at midnight UTC. Its responses say
    how much is used; between responses we count calls ourselves."""

    def __init__(self, limit_15min: int = 100, limit_day: int = 1000, reserve: int = 2):
        self.limit_15min = limit_15min
        self.limit_day = limit_day
        self.reserve = reserve  # calls kept free (e.g. for a token refresh)
        self.used_15min = 0
        self.used_day = 0
        self._window = self._day = -1

    def _roll(self, now: float) -> None:
        window, day = int(now // 900), int(now // 86400)
        if window != self._window:
            self._window, self.used_15min = window, 0
        if day != self._day:
            self._day, self.used_day = day, 0

    def try_acquire(self, now: float | None = None, reserve: int | None = None) -> bool:
        """Count one call, unless it would leave fewer than `reserve` calls free."""
        self._roll(time.time() if now is None else now)
        keep = self.reserve if reserve is None else reserve
        if self.used_15min >= self.limit_15min - keep or self.used_day >= self.limit_day - keep:
            return False
        self.used_15min += 1
        self.used_day += 1
        return True

    def update(self, headers: Mapping[str, str]) -> None:
        limit = headers.get("x-readratelimit-limit") or headers.get("x-ratelimit-limit")
        usage = headers.get("x-readratelimit-usage") or headers.get("x-ratelimit-usage")
        try:
            if limit:
                self.limit_15min, self.limit_day = (int(v) for v in limit.split(",")[:2])
            if usage:
                u15, uday = (int(v) for v in usage.split(",")[:2])
                self.used_15min = max(self.used_15min, u15)
                self.used_day = max(self.used_day, uday)
        except ValueError:
            pass  # unexpected header format: keep our own count

    def exhaust(self) -> None:
        """Strava answered 429: nothing more until the window resets."""
        self.used_15min = self.limit_15min

    def status(self, now: float | None = None) -> dict[str, int]:
        now = time.time() if now is None else now
        self._roll(now)
        return {
            "used_15min": self.used_15min,
            "limit_15min": self.limit_15min,
            "used_day": self.used_day,
            "limit_day": self.limit_day,
            "resets_in_s": int(900 - now % 900),
        }


limiter = RateLimiter()


# ---------------------------------------------------------------- OAuth


def authorize_url(settings: Settings, state: str) -> str:
    query = urlencode(
        {
            "client_id": settings.strava_client_id,
            "redirect_uri": settings.redirect_uri,
            "response_type": "code",
            "approval_prompt": "auto",
            "scope": SCOPE,
            "state": state,
        }
    )
    return f"{STRAVA_URL}/oauth/authorize?{query}"


async def _token_request(settings: Settings, **data: str) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=TIMEOUT) as http:
        response = await http.post(
            f"{STRAVA_URL}/oauth/token",
            data={
                "client_id": settings.strava_client_id,
                "client_secret": settings.strava_client_secret,
                **data,
            },
        )
    if response.status_code != 200:
        raise DomainError(f"Strava refused the login ({response.status_code})", 502)
    return response.json()


async def exchange_code(session: Session, settings: Settings, code: str, scope: str) -> None:
    """Finish the login: trade the code for tokens and store them (replacing any other)."""
    data = await _token_request(settings, code=code, grant_type="authorization_code")
    athlete = data.get("athlete") or {}
    for old in session.exec(select(StravaToken)).all():
        session.delete(old)
    session.add(
        StravaToken(
            athlete_id=athlete["id"],
            firstname=athlete.get("firstname") or "",
            lastname=athlete.get("lastname") or "",
            access_token=data["access_token"],
            refresh_token=data["refresh_token"],
            expires_at=data["expires_at"],
            scope=scope,
        )
    )
    session.commit()


def current_token(session: Session) -> StravaToken | None:
    return session.exec(select(StravaToken)).first()


async def valid_access_token(session: Session, settings: Settings) -> str:
    """Access tokens last 6 hours; refresh when it's about to expire."""
    token = current_token(session)
    if token is None:
        raise NotConnected()
    if token.expires_at > time.time() + 300:
        return token.access_token
    data = await _token_request(
        settings, refresh_token=token.refresh_token, grant_type="refresh_token"
    )
    token.access_token = data["access_token"]
    token.refresh_token = data["refresh_token"]
    token.expires_at = data["expires_at"]
    session.add(token)
    session.commit()
    return token.access_token


# ---------------------------------------------------------------- API calls


class NotFound(Exception):
    """Deleted, private, or not mine."""


class StravaApi:
    """The API calls we use. Each returns None when the rate limit is reached.

    `reserve`: calls to leave free in each window (the background sync keeps some for
    interactive searches)."""

    def __init__(
        self,
        http: httpx.AsyncClient,
        access_token: str,
        rate: RateLimiter = limiter,
        reserve: int | None = None,
    ):
        self.http = http
        self.headers = {"Authorization": f"Bearer {access_token}"}
        self.rate = rate
        self.reserve = reserve
        self.calls = 0

    async def _get(self, path: str, params: dict[str, Any] | None = None) -> Any | None:
        if not self.rate.try_acquire(reserve=self.reserve):
            return None
        self.calls += 1
        try:
            response = await self.http.get(
                f"{API_URL}{path}", params=params, headers=self.headers, timeout=TIMEOUT
            )
        except httpx.HTTPError as exc:
            raise DomainError(f"Could not reach Strava: {exc}", 502) from exc
        self.rate.update(response.headers)
        if response.status_code == 429:
            self.rate.exhaust()
            return None
        if response.status_code == 401:
            raise NotConnected(
                f"Strava refused {path.split('/')[1]} ({response.text[:120]}): please reconnect"
            )
        if response.status_code == 404:
            raise NotFound(path)
        if response.status_code != 200:
            raise DomainError(f"Strava error {response.status_code} on {path}", 502)
        return response.json()

    async def segment(self, segment_id: int) -> dict[str, Any] | None:
        return await self._get(f"/segments/{segment_id}")

    async def starred_segments(self, page: int, per_page: int) -> list[dict[str, Any]] | None:
        return await self._get("/segments/starred", {"page": page, "per_page": per_page})

    async def activities(self, after: int, page: int, per_page: int) -> list[dict[str, Any]] | None:
        """My activities started after `after` (unix seconds), oldest first."""
        return await self._get(
            "/athlete/activities", {"after": after, "page": page, "per_page": per_page}
        )

    async def activity(self, activity_id: int) -> dict[str, Any] | None:
        """With all segment efforts (not only the highlighted ones)."""
        return await self._get(f"/activities/{activity_id}", {"include_all_efforts": "true"})
