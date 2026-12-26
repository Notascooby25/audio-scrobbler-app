from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[2] / ".env")


@dataclass(frozen=True)
class Settings:
    app_name: str = "Audio Scrobbler App"
    app_version: str = os.getenv("APP_VERSION", "0.2.4")
    environment: str = os.getenv("APP_ENV", "development")
    database_url: str = os.getenv("DATABASE_URL", "postgresql+psycopg://scrobbler:scrobbler@db:5432/scrobbler")
    jwt_secret: str = os.getenv("JWT_SECRET", "dev-secret-change-me")
    refresh_token_key: str = os.getenv("REFRESH_TOKEN_KEY", "0123456789abcdef0123456789abcdef")
    ingestion_worker_url: str = os.getenv("INGESTION_WORKER_URL", "http://worker:8001")
    worker_ingestion_token: str = os.getenv("WORKER_INGESTION_TOKEN", "dev-worker-token")
    access_token_ttl_seconds: int = int(os.getenv("ACCESS_TOKEN_TTL_SECONDS", "7776000"))
    dev_user_id: int = int(os.getenv("DEV_USER_ID", "1"))
    dev_user_spotify_id: str = os.getenv("DEV_USER_SPOTIFY_ID", "development-user")
    dev_user_display_name: str = os.getenv("DEV_USER_DISPLAY_NAME", "Development User")
    spotify_client_id: str = os.getenv("SPOTIFY_CLIENT_ID", "")
    spotify_client_secret: str = os.getenv("SPOTIFY_CLIENT_SECRET", "")
    spotify_redirect_uri: str = os.getenv("SPOTIFY_REDIRECT_URI", "http://127.0.0.1:8000/auth/spotify/callback")
    spotify_scopes: str = os.getenv(
        "SPOTIFY_SCOPES",
        "user-read-recently-played user-library-read user-library-modify user-read-currently-playing user-modify-playback-state user-read-playback-state user-follow-read playlist-read-private playlist-read-collaborative playlist-modify-private playlist-modify-public",
    )
    frontend_auth_callback_url: str = os.getenv("FRONTEND_AUTH_CALLBACK_URL", "")
    # Comma-separated Spotify user IDs allowed to sign up or log in.
    # Empty (the default) means unrestricted — matches pre-existing
    # behavior for dev/CI. Set on any host reachable from outside the
    # tailnet/LAN, since Spotify OAuth alone does not vet who's allowed
    # to create an account, only that they have a Spotify login.
    allowed_spotify_user_ids: str = os.getenv("ALLOWED_SPOTIFY_USER_IDS", "")
    spotify_min_request_interval_seconds: float = max(
        float(os.getenv("SPOTIFY_MIN_REQUEST_INTERVAL_SECONDS", "0.5")), 0.0
    )
    enable_deezer_artwork_lookup: bool = os.getenv("ENABLE_DEEZER_LOOKUP", "true").lower() == "true"
    vapid_public_key: str = os.getenv("VAPID_PUBLIC_KEY", "")
    vapid_private_key: str = os.getenv("VAPID_PRIVATE_KEY", "")
    # Contact address sent to push services, e.g. "mailto:you@example.com".
    # Apple in particular can reject placeholder addresses.
    vapid_subject: str = os.getenv("VAPID_SUBJECT", "").strip() or "mailto:admin@example.com"
    setlist_fm_api_key: str = os.getenv("SETLIST_FM_API_KEY", "").strip("'\" \r\n")
    ticketmaster_api_key: str = os.getenv("TICKETMASTER_API_KEY", "").strip("'\" \r\n")
    skiddle_api_key: str = os.getenv("SKIDDLE_API_KEY", "").strip("'\" \r\n")
    # Comma-separated app user ids who may see unreleased Wrapped snapshots (previews and the sample year).
    wrapped_early_access_user_ids: str = os.getenv("WRAPPED_EARLY_ACCESS_USER_IDS", "")
    # First past year to build a quiet "archive" Wrapped for, for everyone (no banner or notification). The years
    # run from this one up to the year before the live release. 0 turns it off.
    wrapped_backfill_from_year: str = os.getenv("WRAPPED_BACKFILL_FROM_YEAR", "2020")
    cors_origins: str = os.getenv(
        "CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000,http://127.0.0.1:3000",
    )

    def allowed_cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    def wrapped_early_access_ids(self) -> list[int]:
        return [int(uid) for uid in self.wrapped_early_access_user_ids.split(",") if uid.strip().isdigit()]

    def wrapped_backfill_year(self) -> int:
        text = self.wrapped_backfill_from_year.strip()
        return int(text) if text.isdigit() else 0

    def allowed_spotify_ids(self) -> list[str]:
        return [uid.strip() for uid in self.allowed_spotify_user_ids.split(",") if uid.strip()]

    def validate(self) -> None:
        if self.environment.lower() == "production":
            if self.jwt_secret == "dev-secret-change-me":
                raise ValueError("JWT_SECRET must be changed in production")
            if self.refresh_token_key == "0123456789abcdef0123456789abcdef":
                raise ValueError("REFRESH_TOKEN_KEY must be changed in production")
            if not self.worker_ingestion_token or self.worker_ingestion_token == "dev-worker-token":
                raise ValueError("WORKER_INGESTION_TOKEN must be set and changed in production")
            if self.database_url == "postgresql+psycopg://scrobbler:scrobbler@db:5432/scrobbler":
                raise ValueError("DATABASE_URL must be configured in production")
            if "*" in self.allowed_cors_origins():
                raise ValueError("CORS_ORIGINS cannot contain wildcard origins in production")
            if not self.spotify_client_id or not self.spotify_client_secret:
                raise ValueError("Spotify OAuth credentials must be configured in production")


settings = Settings()
