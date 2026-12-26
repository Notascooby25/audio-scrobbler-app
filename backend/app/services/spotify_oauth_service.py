from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hmac
from urllib.parse import urlencode

import jwt
import requests
from sqlalchemy.orm import Session

from ..config import settings
from ..models import User
from ..security import encrypt_refresh_token
from .auth_service import create_access_token
from .spotify_rate_gate import (
    DEFAULT_RATE_LIMIT_BACKOFF_SECONDS,
    SpotifyRateLimitedError,
    acquire_spotify_slot,
    endpoint_label,
    mark_spotify_rate_limited,
    record_spotify_request,
    spotify_rate_limit_blocked_until,
)
from .username_service import generate_unique_username

SPOTIFY_AUTHORIZE_URL = "https://accounts.spotify.com/authorize"
SPOTIFY_TOKEN_URL = "https://accounts.spotify.com/api/token"
SPOTIFY_PROFILE_URL = "https://api.spotify.com/v1/me"

__all__ = [
    "DEFAULT_RATE_LIMIT_BACKOFF_SECONDS",
    "SpotifyAccessDeniedError",
    "SpotifyRateLimitedError",
    "build_authorization_url",
    "complete_spotify_callback",
    "create_oauth_state",
    "spotify_rate_limit_blocked_until",
    "validate_oauth_state",
]


class SpotifyAccessDeniedError(Exception):
    """Raised when a Spotify account is not on the allowlist, if one is configured."""


def _mark_spotify_rate_limited(retry_after_header: str | None, *, job: str = "oauth", endpoint: str = "unknown") -> datetime:
    return mark_spotify_rate_limited(retry_after_header, job=job, endpoint=endpoint)


def create_oauth_state(nonce: str | None = None) -> str:
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=10)
    claims: dict[str, object] = {"purpose": "spotify-oauth", "exp": expires_at}
    if nonce is not None:
        claims["nonce"] = nonce
    return jwt.encode(claims, settings.jwt_secret, algorithm="HS256")


def validate_oauth_state(state: str, expected_nonce: str | None = None) -> None:
    claims = jwt.decode(state, settings.jwt_secret, algorithms=["HS256"])
    if claims.get("purpose") != "spotify-oauth":
        raise ValueError("Invalid OAuth state")
    if expected_nonce is not None:
        token_nonce = claims.get("nonce")
        if not isinstance(token_nonce, str) or not hmac.compare_digest(token_nonce, expected_nonce):
            raise ValueError("Invalid OAuth state nonce")


def build_authorization_url(state: str, force_dialog: bool = False) -> str:
    params = {
        "client_id": settings.spotify_client_id,
        "response_type": "code",
        "redirect_uri": settings.spotify_redirect_uri,
        "scope": settings.spotify_scopes,
        "state": state,
    }
    if force_dialog:
        params["show_dialog"] = "true"
    return f"{SPOTIFY_AUTHORIZE_URL}?{urlencode(params)}"


def complete_spotify_callback(
    db: Session, code: str, state: str, expected_nonce: str | None = None
) -> tuple[str, int]:
    validate_oauth_state(state, expected_nonce=expected_nonce)
    token_endpoint = endpoint_label(SPOTIFY_TOKEN_URL)
    acquire_spotify_slot(job="oauth", endpoint=token_endpoint)
    token_response = requests.post(
        SPOTIFY_TOKEN_URL,
        data={
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": settings.spotify_redirect_uri,
        },
        auth=(settings.spotify_client_id, settings.spotify_client_secret),
        timeout=10,
    )
    record_spotify_request(job="oauth", endpoint=token_endpoint, status_code=token_response.status_code)
    if token_response.status_code == 429:
        raise SpotifyRateLimitedError(
            _mark_spotify_rate_limited(token_response.headers.get("Retry-After"), job="oauth", endpoint=token_endpoint)
        )
    token_response.raise_for_status()
    token_data = token_response.json()
    profile_endpoint = endpoint_label(SPOTIFY_PROFILE_URL)
    acquire_spotify_slot(job="oauth", endpoint=profile_endpoint)
    profile_response = requests.get(
        SPOTIFY_PROFILE_URL,
        headers={"Authorization": f"Bearer {token_data['access_token']}"},
        timeout=10,
    )
    record_spotify_request(job="oauth", endpoint=profile_endpoint, status_code=profile_response.status_code)
    if profile_response.status_code == 429:
        raise SpotifyRateLimitedError(
            _mark_spotify_rate_limited(
                profile_response.headers.get("Retry-After"), job="oauth", endpoint=profile_endpoint
            )
        )
    profile_response.raise_for_status()
    profile = profile_response.json()
    spotify_user_id = profile["id"]
    allowed_ids = settings.allowed_spotify_ids()
    if allowed_ids and spotify_user_id not in allowed_ids:
        raise SpotifyAccessDeniedError(spotify_user_id)
    user = db.query(User).filter(User.spotify_user_id == spotify_user_id).first()
    if user is None:
        user = User(
            spotify_user_id=spotify_user_id,
            username=generate_unique_username(db, profile.get("display_name") or spotify_user_id),
            display_name=profile.get("display_name") or spotify_user_id,
            refresh_token_cipher=encrypt_refresh_token(token_data["refresh_token"]),
            is_active=True,
        )
        db.add(user)
    else:
        user.refresh_token_cipher = encrypt_refresh_token(token_data["refresh_token"])
        user.is_active = True
    db.commit()
    db.refresh(user)
    return create_access_token(user.id, token_version=getattr(user, "token_version", 1)), user.id