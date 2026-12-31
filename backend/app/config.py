from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent
FRONTEND_BUILD_DIR = REPO_ROOT / "frontend" / "build"


class Settings(BaseSettings):
    """Read from environment variables or backend/.env (see .env.example)."""

    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", extra="ignore")

    strava_client_id: str = ""
    strava_client_secret: str = ""
    # Address the browser uses to reach the app. Strava sends the user back to
    # {app_url}/api/auth/callback, so its host must match the "Authorization Callback
    # Domain" of the Strava API application.
    app_url: str = "http://localhost:5173"
    db_path: Path = Field(default=REPO_ROOT / "data" / "crown-hunter.db", alias="CROWN_DB_PATH")

    @property
    def redirect_uri(self) -> str:
        return f"{self.app_url.rstrip('/')}/api/auth/callback"

    @property
    def strava_configured(self) -> bool:
        return bool(self.strava_client_id and self.strava_client_secret)


@lru_cache
def get_settings() -> Settings:
    return Settings()
