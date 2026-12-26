from __future__ import annotations

from datetime import datetime, timedelta, timezone

import jwt

from ..config import settings


def create_access_token(user_id: int, expires_in: int | None = None, token_version: int = 1) -> str:
    lifetime = expires_in if expires_in is not None else settings.access_token_ttl_seconds
    expires_at = datetime.now(timezone.utc) + timedelta(seconds=lifetime)
    return jwt.encode(
        {"sub": str(user_id), "tv": token_version, "exp": expires_at},
        settings.jwt_secret,
        algorithm="HS256",
    )


def decode_access_token_claims(token: str) -> tuple[int, int]:
    claims = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
    subject = claims.get("sub")
    if not isinstance(subject, str) or not subject.isdigit():
        raise ValueError("Invalid access token subject")
    tv = claims.get("tv", 1)
    if isinstance(tv, bool) or not isinstance(tv, int) or tv < 1:
        raise ValueError("Invalid access token version")
    return int(subject), tv


def decode_access_token(token: str) -> int:
    user_id, _ = decode_access_token_claims(token)
    return user_id