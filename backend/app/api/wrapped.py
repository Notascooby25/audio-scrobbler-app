from __future__ import annotations

import secrets
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..datetime_utils import utc_now
from ..db import get_db
from ..models import User, YearReview
from ..schemas.wrapped import (
    WrappedBanner,
    WrappedDetailResponse,
    WrappedListResponse,
    WrappedShareResponse,
    WrappedYearEntry,
)
from ..services import wrapped_service
from ..services.wrapped_music_stats import to_london
from .deps import get_current_user
from .ingestion import require_worker_token

# Not "/wrapped": that is the page's own address in the app (/wrapped/2026), so the API needs a different path.
router = APIRouter(prefix="/year-reviews", tags=["wrapped"])

STAGE_ORDER = {"preview": 0, "archive": 1, "unlock": 1, "final": 2}


def _visible_rows(db: Session, user_id: int) -> list[YearReview]:
    """The person's own snapshots they may see. Only the sample year is early-access only."""
    early = user_id in wrapped_service.early_access_ids()
    rows = db.scalars(select(YearReview).where(YearReview.user_id == user_id)).all()
    return [row for row in rows if early or not row.is_sample]


def _newest(rows: list[YearReview]) -> YearReview:
    return max(rows, key=lambda row: STAGE_ORDER[row.stage])


def _entry(rows: list[YearReview]) -> WrappedYearEntry:
    row = _newest(rows)
    music = row.data.get("music") or {}
    top = (music.get("top_artists") or [None])[0] or {}
    return WrappedYearEntry(
        year=row.year,
        status="ready",
        stage=row.stage,
        updated=bool(row.data.get("changed")),
        seen=any(r.seen_at is not None for r in rows),
        is_sample=row.is_sample,
        is_shared=any(r.share_token is not None for r in rows),
        top_artist=top.get("name"),
        top_artist_artwork=top.get("artwork_url"),
        date_from=row.data.get("date_from"),
        date_to=row.data.get("date_to"),
    )


def _banner_year(rows: list[YearReview]) -> int | None:
    """The newest released year the person hasn't opened or dismissed."""
    released: dict[int, list[YearReview]] = {}
    for row in rows:
        if not row.is_sample and row.stage in ("unlock", "final"):
            released.setdefault(row.year, []).append(row)
    for year in sorted(released, reverse=True):
        if not any(r.seen_at or r.dismissed_at for r in released[year]):
            return year
        return None
    return None


@router.get("", response_model=WrappedListResponse)
def list_wrapped(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> WrappedListResponse:
    rows = _visible_rows(db, current_user.id)
    by_year: dict[int, list[YearReview]] = {}
    for row in rows:
        by_year.setdefault(row.year, []).append(row)
    years = [_entry(group) for group in by_year.values()]

    now = utc_now()
    this_year = to_london(now).year
    if (
        this_year >= wrapped_service.FIRST_LIVE_YEAR
        and this_year not in by_year
        and wrapped_service.is_eligible(db, current_user.id, this_year, now)
    ):
        years.append(
            WrappedYearEntry(year=this_year, status="locked", unlocks_at=wrapped_service.unlock_moment(this_year))
        )
    years.sort(key=lambda entry: entry.year, reverse=True)
    banner_year = _banner_year(rows)
    return WrappedListResponse(years=years, banner=WrappedBanner(year=banner_year) if banner_year else None)


def _year_rows_or_404(db: Session, user_id: int, year: int) -> list[YearReview]:
    rows = [row for row in _visible_rows(db, user_id) if row.year == year]
    if not rows:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No Wrapped for that year.")
    return rows


@router.get("/shared/{token}", response_model=WrappedDetailResponse)
def get_shared_wrapped(
    token: str,
    db: Annotated[Session, Depends(get_db)],
) -> WrappedDetailResponse:
    """Public read-only view of a shared Wrapped snapshot."""
    row = db.scalar(select(YearReview).where(YearReview.share_token == token))
    if not row or row.is_sample:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Shared Wrapped not found.")
    owner = db.scalar(select(User).where(User.id == row.user_id))
    owner_name = (owner.display_name or owner.username) if owner else None
    return WrappedDetailResponse(
        year=row.year,
        stage=row.stage,
        is_sample=row.is_sample,
        updated=bool(row.data.get("changed")),
        is_shared=True,
        owner_name=owner_name,
        format_version=row.format_version,
        data=row.data,
    )


@router.get("/{year}", response_model=WrappedDetailResponse)
def get_wrapped(
    year: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> WrappedDetailResponse:
    rows = _year_rows_or_404(db, current_user.id, year)
    row = _newest(rows)
    return WrappedDetailResponse(
        year=row.year,
        stage=row.stage,
        is_sample=row.is_sample,
        updated=bool(row.data.get("changed")),
        is_shared=any(r.share_token is not None for r in rows),
        format_version=row.format_version,
        data=row.data,
    )


@router.post("/{year}/share", response_model=WrappedShareResponse)
def share_wrapped(
    year: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> WrappedShareResponse:
    rows = _year_rows_or_404(db, current_user.id, year)
    row = _newest(rows)
    if row.is_sample:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Sample reviews cannot be shared.")
    if not row.share_token:
        # Reuse an existing token from an earlier stage of the same year if one was already shared.
        existing_token = next((r.share_token for r in rows if r.share_token), None)
        if existing_token:
            for r in rows:
                if r is not row and r.share_token == existing_token:
                    r.share_token = None
            db.flush()
            row.share_token = existing_token
        else:
            row.share_token = secrets.token_urlsafe(24)
        db.commit()
    return WrappedShareResponse(share_token=row.share_token)


@router.delete("/{year}/share", status_code=status.HTTP_204_NO_CONTENT, response_class=Response)
def revoke_wrapped_share(
    year: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    rows = _year_rows_or_404(db, current_user.id, year)
    changed = False
    for row in rows:
        if row.share_token is not None:
            row.share_token = None
            changed = True
    if changed:
        db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{year}/seen", status_code=status.HTTP_204_NO_CONTENT, response_class=Response)
def mark_seen(
    year: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    row = _newest(_year_rows_or_404(db, current_user.id, year))
    if row.seen_at is None:
        row.seen_at = utc_now()
        db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{year}/dismiss", status_code=status.HTTP_204_NO_CONTENT, response_class=Response)
def dismiss(
    year: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    row = _newest(_year_rows_or_404(db, current_user.id, year))
    if row.dismissed_at is None:
        row.dismissed_at = utc_now()
        db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/internal/run-due")
def run_due(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[None, Depends(require_worker_token)],
) -> dict[str, int]:
    """Called by the worker: makes any Wrapped snapshots that are due by the server's clock."""
    return wrapped_service.run_due(db, utc_now())
