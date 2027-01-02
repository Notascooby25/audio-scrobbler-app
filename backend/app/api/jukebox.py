from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from fastapi.security import HTTPAuthorizationCredentials
import jwt
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..api.deps import get_current_user, security
from ..db import get_db
from ..models import ListeningEvent, SavedAlbum, User, UserPreferences
from ..services.auth_service import decode_access_token_claims
from ..services.jukebox_playback_service import (
    SHORTCUT_TOKEN_PREFIX,
    SpotifyPlaybackError,
    get_car_menu,
    preview_jukebox_selection,
    resolve_user_by_shortcut_token,
    roll_and_play,
)

router = APIRouter(prefix="/jukebox", tags=["jukebox"])


class JukeboxAlbumItem(BaseModel):
    id: int
    spotify_album_id: str
    album_name: str
    artist_name: str
    release_date: str | None = None
    release_year: int | None = None
    genres: list[str] | None = None
    duration_ms: int | None = None
    label: str | None = None
    artwork_url: str | None = None
    spotify_url: str | None = None
    added_at: str
    last_picked_at: str | None = None
    play_count: int = 0
    is_liked: bool = False


class JukeboxAlbumsResponse(BaseModel):
    albums: list[JukeboxAlbumItem]
    source: str


class RecordPickRequest(BaseModel):
    album_id: int
    mode: str = "any"


def _hash_seed(seed_str: str) -> int:
    h = 2166136261
    for char in seed_str:
        h ^= ord(char)
        h = (h * 16777619) & 0xFFFFFFFF
    return h


@router.get("/albums", response_model=JukeboxAlbumsResponse)
def get_jukebox_albums(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JukeboxAlbumsResponse:
    prefs = db.query(UserPreferences).filter(UserPreferences.user_id == current_user.id).first()
    source = prefs.jukebox_source if prefs else "spotify_saved"
    archive_limit = getattr(prefs, "jukebox_archive_limit", 100) or 100

    saved_albums = db.query(SavedAlbum).filter(SavedAlbum.user_id == current_user.id).all()

    # If library_archive chosen or user has 0 saved albums, fallback to top scrobbled albums
    if source == "library_archive" or not saved_albums:
        scrobble_albums = (
            db.query(
                ListeningEvent.album_name,
                ListeningEvent.artist_name,
                func.count().label("plays"),
                func.max(ListeningEvent.artwork_url).label("artwork_url"),
                func.min(ListeningEvent.played_at).label("first_played"),
            )
            .filter(
                ListeningEvent.user_id == current_user.id,
                ListeningEvent.album_name.isnot(None),
                ListeningEvent.album_name != "",
            )
            .group_by(ListeningEvent.album_name, ListeningEvent.artist_name)
            .order_by(func.count().desc())
            .limit(archive_limit)
            .all()
        )
        saved_names = {a.album_name.lower() for a in saved_albums if a.album_name}
        items = []
        for idx, row in enumerate(scrobble_albums):
            items.append(
                JukeboxAlbumItem(
                    id=idx + 1,
                    spotify_album_id=f"archive-{idx + 1}",
                    album_name=row.album_name,
                    artist_name=row.artist_name,
                    artwork_url=row.artwork_url,
                    added_at=row.first_played.isoformat()
                    if row.first_played
                    else datetime.now(timezone.utc).isoformat(),
                    play_count=row.plays,
                    genres=[],
                    is_liked=row.album_name.lower() in saved_names,
                )
            )
        return JukeboxAlbumsResponse(albums=items, source="library_archive")

    # Aggregate play counts for saved albums from listening_events
    album_names = {a.album_name for a in saved_albums if a.album_name}
    counts_map = {}
    if album_names:
        counts = (
            db.query(ListeningEvent.album_name, ListeningEvent.artist_name, func.count().label("plays"))
            .filter(
                ListeningEvent.user_id == current_user.id,
                ListeningEvent.album_name.in_(album_names),
            )
            .group_by(ListeningEvent.album_name, ListeningEvent.artist_name)
            .all()
        )
        for c in counts:
            counts_map[(c.album_name.lower(), c.artist_name.lower())] = c.plays

    items = []
    for a in saved_albums:
        plays = counts_map.get((a.album_name.lower(), a.artist_name.lower()), 0)
        items.append(
            JukeboxAlbumItem(
                id=a.id,
                spotify_album_id=a.spotify_album_id,
                album_name=a.album_name,
                artist_name=a.artist_name,
                release_date=a.release_date,
                release_year=a.release_year,
                genres=a.genres or [],
                duration_ms=a.duration_ms,
                label=a.label,
                artwork_url=a.artwork_url,
                spotify_url=a.spotify_url,
                added_at=a.added_at.isoformat(),
                last_picked_at=a.last_picked_at.isoformat() if a.last_picked_at else None,
                play_count=plays,
                is_liked=True,
            )
        )
    return JukeboxAlbumsResponse(albums=items, source="spotify_saved")


@router.post("/record-pick")
def record_pick(
    payload: RecordPickRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    album = (
        db.query(SavedAlbum).filter(SavedAlbum.id == payload.album_id, SavedAlbum.user_id == current_user.id).first()
    )
    if album:
        album.last_picked_at = datetime.now(timezone.utc)
        db.commit()
    return {"status": "ok"}


@router.get("/daily", response_model=JukeboxAlbumItem)
def get_daily_album(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> JukeboxAlbumItem:
    res = get_jukebox_albums(db, current_user)
    if not res.albums:
        raise HTTPException(status_code=404, detail="No albums available for daily pick")
    today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    seed = _hash_seed(today_str)
    sorted_albums = sorted(res.albums, key=lambda a: a.id)
    daily = sorted_albums[seed % len(sorted_albums)]
    return daily


class RollAndPlayRequest(BaseModel):
    source: (
        Literal[
            "library",
            "1001",
            "rough_trade",
            "song",
            "history",
            "daily",
            "forgotten",
            "on_this_day",
            "gig_prep",
            "gig_prep_next",
            "bbc_6music",
            "friends_recs",
        ]
        | None
    ) = None
    mode: Literal["any", "unplayed", "least", "most", "heavy", "hidden_gems", "recent"] = "any"
    queue_order: Literal["random", "most_played", "least_played", "newest"] = "random"
    decade: int | str | None = None
    decades: list[int | str] | int | str | None = None
    year: int | str | None = None
    years: list[int | str] | int | str | None = None
    genre: str | None = None
    genres: list[str] | str | None = None
    device_id: str | None = None
    spotify_uri: str | None = None
    title: str | None = None
    artist: str | None = None
    artwork_url: str | None = None


class PreviewSampleItem(BaseModel):
    title: str
    artist: str
    year: int | None = None


class JukeboxPreviewResponse(BaseModel):
    source: str
    kind: str
    match_count: int
    sample: list[PreviewSampleItem]


class RollAndPlayResponse(BaseModel):
    status: str
    source: str
    kind: str
    title: str
    artist: str
    album: str | None = None
    artwork_url: str | None = None
    spotify_uri: str
    spotify_url: str | None = None


class CarMenuDailyPick(BaseModel):
    title: str
    artist: str
    artwork_url: str | None = None
    spotify_uri: str | None = None
    spotify_url: str | None = None


class CarMenuForgottenTrack(BaseModel):
    track_name: str
    artist_name: str
    album_name: str | None = None
    artwork_url: str | None = None
    play_count: int = 0
    context_badge: str = ""
    spotify_uri: str | None = None


class CarMenuNextGig(BaseModel):
    artist_name: str
    venue_name: str = ""
    city: str = ""
    event_date: str


class CarMenuResponse(BaseModel):
    daily_pick: CarMenuDailyPick | None = None
    forgotten_favorites: list[CarMenuForgottenTrack]
    next_gig: CarMenuNextGig | None = None


def _get_jukebox_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(security),
    x_jukebox_token: str | None = Header(default=None, alias="X-Jukebox-Token"),
    db: Session = Depends(get_db),
) -> User:
    if x_jukebox_token:
        user = resolve_user_by_shortcut_token(db, x_jukebox_token)
        if user is not None:
            return user
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid shortcut token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = credentials.credentials
    if token.startswith(SHORTCUT_TOKEN_PREFIX):
        user = resolve_user_by_shortcut_token(db, token)
        if user is not None:
            return user
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid shortcut token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        user_id, token_version = decode_access_token_claims(token)
    except (ValueError, jwt.InvalidTokenError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = db.query(User).filter(User.id == user_id, User.is_active.is_(True)).first()
    if user is None or getattr(user, "token_version", 1) != token_version:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


@router.get("/car-menu", response_model=CarMenuResponse)
def get_car_menu_endpoint(
    forgotten_limit: int = Query(default=15, ge=1, le=50),
    db: Session = Depends(get_db),
    current_user: User = Depends(_get_jukebox_user),
) -> CarMenuResponse:
    data = get_car_menu(db, current_user, forgotten_limit=forgotten_limit)
    return CarMenuResponse(**data)


@router.post("/preview", response_model=JukeboxPreviewResponse)
def preview_jukebox_endpoint(
    payload: RollAndPlayRequest | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(_get_jukebox_user),
) -> JukeboxPreviewResponse:
    req = payload or RollAndPlayRequest()
    try:
        result = preview_jukebox_selection(
            db,
            current_user,
            source=req.source,
            mode=req.mode,
            queue_order=req.queue_order,
            decade=req.decade,
            decades=req.decades,
            year=req.year,
            years=req.years,
            genre=req.genre,
            genres=req.genres,
        )
    except SpotifyPlaybackError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    return JukeboxPreviewResponse(**result)


@router.post("/roll-and-play", response_model=RollAndPlayResponse)
def roll_and_play_endpoint(
    payload: RollAndPlayRequest | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(_get_jukebox_user),
) -> RollAndPlayResponse:
    req = payload or RollAndPlayRequest()
    try:
        result = roll_and_play(
            db,
            current_user,
            source=req.source,
            mode=req.mode,
            queue_order=req.queue_order,
            decade=req.decade,
            decades=req.decades,
            year=req.year,
            years=req.years,
            genre=req.genre,
            genres=req.genres,
            device_id=req.device_id,
            spotify_uri=req.spotify_uri,
            title=req.title,
            artist=req.artist,
            artwork_url=req.artwork_url,
        )
    except SpotifyPlaybackError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    return RollAndPlayResponse(**result)
