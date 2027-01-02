from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..api.deps import get_current_user, resolve_viewable_user_id
from ..api.ingestion import require_worker_token
from ..datetime_utils import utc_now
from ..db import get_db
from ..models import AttendedConcert, SpotifyFollowedArtist, User
from ..schemas.setlists import (
    AddCompanionsRequest,
    ArtistLeaderboardItem,
    AttendedConcertResponse,
    BadgeItem,
    DayOfWeekCadenceItem,
    DeleteConcertResponse,
    DiscoveredGigsResponse,
    FileImportRequest,
    FileImportResponse,
    GigAttendDiscoveryResponse,
    GigBillResponse,
    GigCadenceMatrixResponse,
    FurthestGigsResponse,
    GigBumpResponse,
    GigCompanionsResponse,
    GigInterestResponse,
    GigInviteItem,
    GigMapPinItem,
    GigsByPeriodResponse,
    GigSurgeItem,
    GigTravelAndVenuesResponse,
    LiveFirstDiscoveryItem,
    LiveGapItem,
    SetlistImportJobResponse,
    LogBillActRequest,
    LogAttendanceRequest,
    LogManualConcertRequest,
    SetlistImportRequest,
    SetlistPreviewItem,
    SetlistPreviewResponse,
    SongLeaderboardItem,
    UpdateConcertNotesRequest,
    UpdateConcertRequest,
    VenueLeaderboardItem,
)
from ..services.gig_discovery_service import (
    attend_discovered_gig,
    query_discovered_gigs,
    set_gig_interest,
)
from ..services.gig_discovery_sync_service import sync_discovered_gigs
from ..services.gig_distance_service import furthest_gigs, geocode_pending_venues
from ..services.gig_badges_service import GigBadgesService
from ..services.gig_reports_service import GigReportsService
from ..services.setlist_profile_export_service import ProfileExportTooLargeError, build_profile_export
from ..services.setlist_artwork_service import backfill_live_albums, backfill_live_artwork
from ..services.setlist_attendance_service import DuplicateGigError, SetlistAttendanceService
from ..services.setlist_service import (
    SetlistApiAuthError,
    SetlistApiKeyMissingError,
    SetlistRateLimitError,
    SetlistService,
    SetlistUserNotFoundError,
)
from ..services.setlist_file_import_service import FileImportError, import_gigs_from_file
from ..services import setlist_companion_service as companions
from ..services import setlist_import_job_service as import_jobs
from ..services.setlist_import_service import sync_user_setlist_history
from ..services.setlist_stats_service import SetlistStatsService

router = APIRouter(prefix="/setlists", tags=["setlists"])


def _already_logged(exc: DuplicateGigError) -> HTTPException:
    existing = exc.existing
    return HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail={
            "code": "already_logged",
            "message": "Gig already logged.",
            "same_show": exc.same_show,
            "existing": {
                "id": existing.id,
                "artist_name": existing.artist_name,
                "venue_name": existing.venue_name,
                "city": existing.city,
                "event_date": existing.event_date.isoformat() if existing.event_date else None,
            },
        },
    )


@router.get("/status")
def get_setlist_status(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    service = SetlistService(db=db)
    return service.get_status()


@router.get("/search")
def search_setlists(
    artist_name: str | None = Query(None),
    country_code: str | None = Query(None),
    year: int | None = Query(None),
    month: int | None = Query(None, ge=1, le=12),
    venue_name: str | None = Query(None),
    setlist_url_or_id: str | None = Query(None),
    p: int = Query(1, ge=1),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    service = SetlistService(db=db)
    try:
        return service.search_setlists(
            artist_name=artist_name,
            country_code=country_code,
            year=year,
            month=month,
            venue_name=venue_name,
            setlist_url_or_id=setlist_url_or_id,
            p=p,
        )
    except SetlistApiKeyMissingError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except SetlistApiAuthError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc
    except SetlistRateLimitError as exc:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)) from exc


@router.get("/venue-support")
def get_venue_date_support_acts(
    venue_id: str = Query(...),
    event_date: str = Query(...),  # dd-MM-yyyy
    exclude_setlist_id: str | None = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[dict[str, Any]]:
    service = SetlistService(db=db)
    try:
        return service.get_venue_date_setlists(
            venue_id=venue_id,
            event_date_str=event_date,
            exclude_setlist_id=exclude_setlist_id,
        )
    except SetlistRateLimitError as exc:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)) from exc


def _hide_notes(gigs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Gig notes are private: followers see everything else about a gig."""
    return [{**gig, "notes": None} for gig in gigs]


@router.get("/attendances")
def list_attendances(
    limit: int = Query(50, ge=1, le=2000),
    offset: int = Query(0, ge=0),
    user_id: int | None = Query(default=None, description="Optional: view a followed user's gigs."),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[dict[str, Any]]:
    target_user_id = resolve_viewable_user_id(db, current_user, user_id)
    gigs = SetlistStatsService(db=db).get_my_gigs(user_id=target_user_id, limit=limit, offset=offset)
    return gigs if target_user_id == current_user.id else _hide_notes(gigs)


@router.post("/attend", response_model=AttendedConcertResponse, status_code=status.HTTP_201_CREATED)
def attend_concert(
    payload: LogAttendanceRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AttendedConcertResponse:
    setlist_svc = SetlistService(db=db)
    attendance_svc = SetlistAttendanceService(db=db, setlist_service=setlist_svc)
    try:
        concert = attendance_svc.log_concert_attendance(
            user_id=current_user.id,
            setlist_id=payload.setlist_id,
            support_setlist_ids=payload.support_setlist_ids,
            notes=payload.notes,
            allow_duplicate=payload.allow_duplicate,
        )
        return AttendedConcertResponse.model_validate(concert)
    except DuplicateGigError as exc:
        raise _already_logged(exc) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except SetlistRateLimitError as exc:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)) from exc


@router.post("/manual", response_model=AttendedConcertResponse, status_code=status.HTTP_201_CREATED)
def log_manual_concert(
    payload: LogManualConcertRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AttendedConcertResponse:
    setlist_svc = SetlistService(db=db)
    attendance_svc = SetlistAttendanceService(db=db, setlist_service=setlist_svc)
    try:
        concert = attendance_svc.log_manual_concert(
            user_id=current_user.id,
            artist_name=payload.artist_name,
            venue_name=payload.venue_name,
            city=payload.city,
            country=payload.country,
            event_date_str=payload.event_date,
            notes=payload.notes,
            setlist_url=payload.setlist_url,
            allow_duplicate=payload.allow_duplicate,
            is_festival=payload.is_festival,
            festival_name=payload.festival_name,
            is_cover_band=payload.is_cover_band,
            is_support_act=payload.is_support_act,
        )
        if payload.ticket_price is not None:
            concert.ticket_price = round(payload.ticket_price, 2)
            db.commit()
            db.refresh(concert)
        return AttendedConcertResponse.model_validate(concert)
    except DuplicateGigError as exc:
        raise _already_logged(exc) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.patch("/{concert_id}", response_model=AttendedConcertResponse)
def update_concert(
    concert_id: int,
    payload: UpdateConcertRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AttendedConcertResponse:
    attendance_svc = SetlistAttendanceService(db=db, setlist_service=SetlistService(db=db))
    try:
        concert = attendance_svc.update_concert_details(
            user_id=current_user.id,
            concert_id=concert_id,
            artist_name=payload.artist_name,
            venue_name=payload.venue_name,
            city=payload.city,
            country=payload.country,
            event_date_str=payload.event_date,
            tour_name=payload.tour_name,
            allow_duplicate=payload.allow_duplicate,
            is_festival=payload.is_festival,
            festival_name=payload.festival_name,
            is_cover_band=payload.is_cover_band,
            is_support_act=payload.is_support_act,
        )
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Gig not found.") from exc
    except DuplicateGigError as exc:
        raise _already_logged(exc) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    if "ticket_price" in payload.model_fields_set:
        concert.ticket_price = round(payload.ticket_price, 2) if payload.ticket_price is not None else None
        db.commit()
        db.refresh(concert)
    return AttendedConcertResponse.model_validate(concert)


@router.patch("/{concert_id}/notes", response_model=AttendedConcertResponse)
def update_concert_notes(
    concert_id: int,
    payload: UpdateConcertNotesRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AttendedConcertResponse:
    setlist_svc = SetlistService(db=db)
    attendance_svc = SetlistAttendanceService(db=db, setlist_service=setlist_svc)
    try:
        concert = attendance_svc.update_concert_notes(
            user_id=current_user.id,
            concert_id=concert_id,
            notes=payload.notes,
        )
        return AttendedConcertResponse.model_validate(concert)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/setlist/{setlist_id}")
def get_setlist_detail(
    setlist_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    # Check if the user already logged this setlist locally
    logged = db.query(AttendedConcert).filter_by(user_id=current_user.id, setlist_id=setlist_id).first()
    if logged and logged.raw_data and isinstance(logged.raw_data, dict):
        res = dict(logged.raw_data)
        res["notes"] = logged.notes
        res["already_logged"] = True
        res["logged_concert_id"] = logged.id
        return res

    service = SetlistService(db=db)
    try:
        data = service.get_setlist(setlist_id)
        if not data:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Setlist {setlist_id} not found.")
        return data
    except SetlistApiKeyMissingError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except SetlistRateLimitError as exc:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)) from exc
    except Exception as exc:
        if isinstance(exc, HTTPException):
            raise
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Failed to fetch setlist: {exc}") from exc


@router.delete("/{concert_id}", response_model=DeleteConcertResponse)
def delete_attendance(
    concert_id: int,
    include_support_acts: bool = Query(True),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DeleteConcertResponse:
    setlist_svc = SetlistService(db=db)
    attendance_svc = SetlistAttendanceService(db=db, setlist_service=setlist_svc)
    count = attendance_svc.delete_concert_attendance(
        user_id=current_user.id,
        concert_id=concert_id,
        include_support_acts=include_support_acts,
    )
    return DeleteConcertResponse(deleted_count=count)


@router.post("/{concert_id}/refresh", response_model=AttendedConcertResponse)
def refresh_setlist(
    concert_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AttendedConcertResponse:
    setlist_svc = SetlistService(db=db)
    attendance_svc = SetlistAttendanceService(db=db, setlist_service=setlist_svc)
    try:
        concert = attendance_svc.refresh_concert_setlist(user_id=current_user.id, concert_id=concert_id)
        return AttendedConcertResponse.model_validate(concert)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except SetlistRateLimitError as exc:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)) from exc


@router.get("/attendances/{concert_id}", response_model=AttendedConcertResponse)
def get_attendance(
    concert_id: int,
    user_id: int | None = Query(default=None, description="Optional: view a followed user's gigs."),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AttendedConcertResponse:
    target_user_id = resolve_viewable_user_id(db, current_user, user_id)
    gig = SetlistStatsService(db=db).get_gig(user_id=target_user_id, concert_id=concert_id)
    if gig is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Gig not found.")
    response = AttendedConcertResponse.model_validate(gig)
    return response if target_user_id == current_user.id else response.model_copy(update={"notes": None})


@router.get("/attendances/{concert_id}/bill", response_model=GigBillResponse)
def get_attendance_bill(
    concert_id: int,
    user_id: int | None = Query(default=None, description="Optional: view a followed user's gigs."),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    target_user_id = resolve_viewable_user_id(db, current_user, user_id)
    stats_svc = SetlistStatsService(db=db)
    gig = stats_svc.get_gig(user_id=target_user_id, concert_id=concert_id)
    if gig is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Gig not found.")
    return stats_svc.get_gig_bill(user_id=target_user_id, gig=gig, setlist_service=SetlistService(db=db))


@router.post(
    "/attendances/{concert_id}/bill",
    response_model=AttendedConcertResponse,
    status_code=status.HTTP_201_CREATED,
)
def log_attendance_bill_act(
    concert_id: int,
    payload: LogBillActRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AttendedConcert:
    gig = SetlistStatsService(db=db).get_gig(user_id=current_user.id, concert_id=concert_id)
    if gig is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Gig not found.")
    attendance_svc = SetlistAttendanceService(db=db, setlist_service=SetlistService(db=db))
    try:
        return attendance_svc.log_bill_act(user_id=current_user.id, gig=gig, setlist_id=payload.setlist_id)
    except DuplicateGigError as exc:
        raise _already_logged(exc) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except SetlistRateLimitError as exc:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)) from exc


@router.get("/attendances/{concert_id}/companions", response_model=GigCompanionsResponse)
def get_gig_companions(
    concert_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    try:
        return companions.list_companions(db, current_user.id, concert_id)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Gig not found.") from exc


@router.post("/attendances/{concert_id}/companions", response_model=GigCompanionsResponse)
def add_gig_companions(
    concert_id: int,
    payload: AddCompanionsRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    try:
        return companions.add_companions(db, current_user, concert_id, payload.friend_ids)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Gig not found.") from exc
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc


@router.delete("/attendances/{concert_id}/companions/{friend_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_gig_companion(
    concert_id: int,
    friend_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    try:
        removed = companions.remove_companion(db, current_user.id, concert_id, friend_id)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Gig not found.") from exc
    if not removed:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="They aren't on this gig.")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/attendances/{concert_id}/add-to-mine",
    response_model=AttendedConcertResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_friends_gig_to_mine(
    concert_id: int,
    user_id: int = Query(..., description="The followed user whose gig this is."),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AttendedConcert:
    owner_id = resolve_viewable_user_id(db, current_user, user_id)
    try:
        return companions.add_friends_gig(db, current_user, owner_id, concert_id)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Gig not found.") from exc
    except DuplicateGigError as exc:
        raise _already_logged(exc) from exc


@router.get("/invites", response_model=list[GigInviteItem])
def get_gig_invites(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[dict[str, Any]]:
    return companions.list_invites(db, current_user.id)


@router.post("/invites/{invite_id}/add", response_model=AttendedConcertResponse)
def add_invited_gig(
    invite_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AttendedConcertResponse:
    try:
        gig = companions.add_invited_gig(db, current_user, invite_id)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return AttendedConcertResponse.model_validate(gig)


@router.post("/invites/{invite_id}/dismiss", status_code=status.HTTP_204_NO_CONTENT)
def dismiss_gig_invite(
    invite_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    try:
        companions.dismiss_invite(db, current_user.id, invite_id)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/stats/artists", response_model=list[ArtistLeaderboardItem])
def get_artists_seen_leaderboard(
    user_id: int | None = Query(default=None, description="Optional: view a followed user's gigs."),
    year: int | None = Query(default=None, ge=1900, le=2100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[ArtistLeaderboardItem]:
    target_user_id = resolve_viewable_user_id(db, current_user, user_id)
    items = SetlistStatsService(db=db).get_artists_seen_leaderboard(target_user_id, year=year)
    if target_user_id != current_user.id:
        items = [{**item, "gigs": _hide_notes(item["gigs"])} for item in items]
    return [ArtistLeaderboardItem.model_validate(item) for item in items]


@router.get("/stats/songs", response_model=list[SongLeaderboardItem])
def get_songs_heard_leaderboard(
    limit: int = Query(1000, ge=1, le=2000),
    user_id: int | None = Query(default=None, description="Optional: view a followed user's gigs."),
    year: int | None = Query(default=None, ge=1900, le=2100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[SongLeaderboardItem]:
    target_user_id = resolve_viewable_user_id(db, current_user, user_id)
    stats_svc = SetlistStatsService(db=db)
    return [
        SongLeaderboardItem.model_validate(item)
        for item in stats_svc.get_songs_heard_leaderboard(target_user_id, limit=limit, year=year)
    ]


@router.get("/stats/venues", response_model=list[VenueLeaderboardItem])
def get_venues_visited_leaderboard(
    user_id: int | None = Query(default=None, description="Optional: view a followed user's gigs."),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[VenueLeaderboardItem]:
    target_user_id = resolve_viewable_user_id(db, current_user, user_id)
    stats_svc = SetlistStatsService(db=db)
    return [
        VenueLeaderboardItem.model_validate(item) for item in stats_svc.get_venues_visited_leaderboard(target_user_id)
    ]


@router.get("/stats/gigs-by-period", response_model=GigsByPeriodResponse)
def get_gigs_by_period(
    user_id: int | None = Query(default=None, description="Optional: view a followed user's gigs."),
    year: int | None = Query(default=None, ge=1900, le=2100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> GigsByPeriodResponse:
    target_user_id = resolve_viewable_user_id(db, current_user, user_id)
    return GigsByPeriodResponse.model_validate(GigReportsService(db=db).get_gigs_by_period(target_user_id, year=year))


@router.get("/stats/live-gap", response_model=list[LiveGapItem])
def get_live_gap(
    user_id: int | None = Query(default=None, description="Optional: view a followed user's gigs."),
    year: int | None = Query(default=None, ge=1900, le=2100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[LiveGapItem]:
    target_user_id = resolve_viewable_user_id(db, current_user, user_id)
    return [
        LiveGapItem.model_validate(item) for item in GigReportsService(db=db).get_live_gap(target_user_id, year=year)
    ]


@router.get("/stats/furthest-gigs", response_model=FurthestGigsResponse)
def get_furthest_gigs(
    year: int | None = Query(default=None, ge=1900, le=2100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> FurthestGigsResponse:
    # Your own gigs only: distances from home would give away where a followed person lives
    return FurthestGigsResponse.model_validate(furthest_gigs(db, current_user.id, year=year))


@router.get("/stats/gig-bump", response_model=GigBumpResponse)
def get_gig_bump(
    user_id: int | None = Query(default=None, description="Optional: view a followed user's gigs."),
    year: int | None = Query(default=None, ge=1900, le=2100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> GigBumpResponse:
    target_user_id = resolve_viewable_user_id(db, current_user, user_id)
    return GigBumpResponse.model_validate(GigReportsService(db=db).get_gig_bump(target_user_id, year=year))


@router.get("/stats/travel-and-venues", response_model=GigTravelAndVenuesResponse)
def get_gig_travel_and_venues(
    user_id: int | None = Query(default=None, description="Optional: view a followed user's gigs."),
    year: int | None = Query(default=None, ge=1900, le=2100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> GigTravelAndVenuesResponse:
    target_user_id = resolve_viewable_user_id(db, current_user, user_id)
    # If viewing another user's gigs, suppress home-based distance calculations to preserve location privacy
    stats = GigReportsService(db=db).get_gig_travel_and_venues(target_user_id, year=year)
    if target_user_id != current_user.id:
        stats["home_set"] = False
        stats["home_city"] = None
        stats["home_lat"] = None
        stats["home_lng"] = None
        stats["total_distance_km"] = 0
        stats["located_events"] = 0
        stats["pending_events"] = 0
    return GigTravelAndVenuesResponse.model_validate(stats)


@router.get("/stats/badges", response_model=list[BadgeItem])
def get_gig_badges(
    user_id: int | None = Query(default=None, description="Optional: view a followed user's badges."),
    year: int | None = Query(default=None, ge=1900, le=2100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[BadgeItem]:
    target_user_id = resolve_viewable_user_id(db, current_user, user_id)
    return [BadgeItem.model_validate(b) for b in GigBadgesService(db=db).evaluate_badges(target_user_id, year=year)]


@router.get("/stats/live-first", response_model=list[LiveFirstDiscoveryItem])
def get_live_first_discoveries(
    user_id: int | None = Query(default=None, description="Optional: view a followed user's discoveries."),
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[LiveFirstDiscoveryItem]:
    target_user_id = resolve_viewable_user_id(db, current_user, user_id)
    return [
        LiveFirstDiscoveryItem.model_validate(item)
        for item in GigReportsService(db=db).get_live_first_discoveries(target_user_id, limit=limit)
    ]


@router.get("/stats/surge-leaderboard", response_model=list[GigSurgeItem])
def get_gig_surge_leaderboard(
    user_id: int | None = Query(default=None, description="Optional: view a followed user's gig surge."),
    limit: int = Query(default=5, ge=1, le=50),
    year: int | None = Query(default=None, ge=1900, le=2100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[GigSurgeItem]:
    target_user_id = resolve_viewable_user_id(db, current_user, user_id)
    return [
        GigSurgeItem.model_validate(item)
        for item in GigReportsService(db=db).get_gig_surge_leaderboard(target_user_id, limit=limit, year=year)
    ]


@router.get("/stats/day-of-week", response_model=list[DayOfWeekCadenceItem])
def get_gig_day_of_week(
    user_id: int | None = Query(default=None, description="Optional: view a followed user's gig cadence."),
    year: int | None = Query(default=None, ge=1900, le=2100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[DayOfWeekCadenceItem]:
    target_user_id = resolve_viewable_user_id(db, current_user, user_id)
    return [
        DayOfWeekCadenceItem.model_validate(item)
        for item in GigReportsService(db=db).get_gigs_day_of_week(target_user_id, year=year)
    ]


@router.get("/stats/map-pins", response_model=list[GigMapPinItem])
def get_gig_map_pins(
    user_id: int | None = Query(default=None, description="Optional: view a followed user's gig map pins."),
    year: int | None = Query(default=None, ge=1900, le=2100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[GigMapPinItem]:
    target_user_id = resolve_viewable_user_id(db, current_user, user_id)
    return [
        GigMapPinItem.model_validate(item)
        for item in GigReportsService(db=db).get_gig_map_pins(target_user_id, year=year)
    ]


@router.get("/stats/cadence-matrix", response_model=GigCadenceMatrixResponse)
def get_gig_cadence_matrix(
    user_id: int | None = Query(default=None, description="Optional: view a followed user's gig cadence matrix."),
    year: int | None = Query(default=None, ge=1900, le=2100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> GigCadenceMatrixResponse:
    target_user_id = resolve_viewable_user_id(db, current_user, user_id)
    return GigCadenceMatrixResponse.model_validate(
        GigReportsService(db=db).get_gig_cadence_matrix(target_user_id, year=year)
    )


@router.get("/export")
def export_gigs(
    format: str = Query("json"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    stats_svc = SetlistStatsService(db=db)
    content, media_type = stats_svc.export_attended_gigs(current_user.id, format=format)
    filename = f"attended_gigs.{format.lower()}"
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@router.get("/import/profile-export")
def export_profile_gigs(
    username: str = Query(..., min_length=1, max_length=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    """Every show on a Setlist.fm profile in the import file format. Importing the file
    later uses no Setlist.fm calls, so a profile only needs fetching once."""
    service = SetlistService(db=db)
    try:
        content, _exported, _skipped = build_profile_export(service, username.strip())
    except ProfileExportTooLargeError as exc:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail=str(exc)) from exc
    except SetlistApiKeyMissingError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except SetlistApiAuthError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc
    except SetlistUserNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except SetlistRateLimitError as exc:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Failed to export setlists for {username}: {exc}",
        ) from exc
    return Response(
        content=content,
        media_type="application/json",
        headers={"Content-Disposition": "attachment; filename=setlist-profile-export.json"},
    )


@router.get("/import/preview", response_model=SetlistPreviewResponse)
def preview_user_setlists(
    username: str = Query(..., min_length=1, max_length=100),
    page: int = Query(1, ge=1),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> SetlistPreviewResponse:
    service = SetlistService(db=db)
    try:
        data = service.get_user_attended(username=username.strip(), p=page)
    except SetlistApiKeyMissingError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except SetlistApiAuthError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc
    except SetlistUserNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except SetlistRateLimitError as exc:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Failed to fetch setlists for {username}: {exc}",
        ) from exc

    setlists = data.get("setlist", []) if isinstance(data, dict) else []
    total = int(data.get("total", 0)) if isinstance(data, dict) else 0
    items_per_page = int(data.get("itemsPerPage", 20)) if isinstance(data, dict) else 20
    total_pages = (total + items_per_page - 1) // items_per_page if items_per_page > 0 else 1

    setlist_ids = [s.get("id") for s in setlists if isinstance(s, dict) and s.get("id")]
    logged_ids = set()
    if setlist_ids:
        rows = (
            db.query(AttendedConcert.setlist_id)
            .filter(AttendedConcert.user_id == current_user.id, AttendedConcert.setlist_id.in_(setlist_ids))
            .all()
        )
        logged_ids = {r[0] for r in rows}

    items: list[SetlistPreviewItem] = []
    for s in setlists:
        if not isinstance(s, dict) or not s.get("id"):
            continue
        sid = s["id"]
        artist = s.get("artist", {}).get("name", "Unknown Artist")
        venue_obj = s.get("venue", {}) if isinstance(s.get("venue"), dict) else {}
        venue_name = venue_obj.get("name", "Unknown Venue")
        city_obj = venue_obj.get("city", {}) if isinstance(venue_obj.get("city"), dict) else {}
        city = city_obj.get("name", "")
        country = city_obj.get("country", {}).get("name", "") if isinstance(city_obj.get("country"), dict) else ""
        tour_name = s.get("tour", {}).get("name") if isinstance(s.get("tour"), dict) else None
        event_date = s.get("eventDate", "")
        setlist_url = s.get("url")

        sets = s.get("sets", {}).get("set", []) if isinstance(s.get("sets"), dict) else []
        song_count = 0
        if isinstance(sets, list):
            for subset in sets:
                if isinstance(subset, dict):
                    songs = subset.get("song", [])
                    if isinstance(songs, list):
                        song_count += len(songs)

        items.append(
            SetlistPreviewItem(
                setlist_id=sid,
                artist_name=artist,
                venue_name=venue_name,
                city=city,
                country=country,
                event_date=event_date,
                tour_name=tour_name,
                setlist_url=setlist_url,
                song_count=song_count,
                already_logged=sid in logged_ids,
            )
        )

    return SetlistPreviewResponse(
        items=items,
        page=page,
        items_per_page=items_per_page,
        total=total,
        total_pages=total_pages,
    )


@router.get("/discover", response_model=DiscoveredGigsResponse)
def get_discovered_gigs(
    scope: str | None = Query(default=None),
    only_my_artists: bool | None = Query(default=None),
    radius_miles: int | None = Query(default=None, ge=1, le=100),
    date_window: str | None = Query(default=None),
    only_new: bool | None = Query(default=None),
    only_interested: bool | None = Query(default=None),
    scale: Literal["all", "major", "grassroots"] | None = Query(default=None),
    include_open_mic: bool | None = Query(default=None),
    include_covers: bool | None = Query(default=None),
    include_classical: bool | None = Query(default=None),
    include_tributes: bool | None = Query(default=None),
    country: str | None = Query(default=None),
    cities: str | None = Query(default=None, max_length=2000),
    q: str | None = Query(default=None, max_length=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    return query_discovered_gigs(
        db,
        current_user.id,
        scope=scope,
        only_my_artists=only_my_artists,
        radius_miles=radius_miles,
        date_window=date_window,
        only_new=only_new,
        only_interested=only_interested,
        scale=scale,
        include_open_mic=include_open_mic,
        include_covers=include_covers,
        include_classical=include_classical,
        include_tributes=include_tributes,
        country=country,
        cities=cities,
        q=q,
    )


@router.post("/discover/{gig_id}/interest", response_model=GigInterestResponse)
def mark_discovered_gig_interested(
    gig_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    try:
        interested = set_gig_interest(db, current_user.id, gig_id, True)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return {"gig_id": gig_id, "is_interested": interested}


@router.delete("/discover/{gig_id}/interest", response_model=GigInterestResponse)
def unmark_discovered_gig_interested(
    gig_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    try:
        interested = set_gig_interest(db, current_user.id, gig_id, False)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return {"gig_id": gig_id, "is_interested": interested}


@router.post("/discover/{gig_id}/attend", response_model=GigAttendDiscoveryResponse)
def attend_from_discovered_gig(
    gig_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    try:
        concert = attend_discovered_gig(db, current_user.id, gig_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return {
        "concert_id": concert.id,
        "artist_name": concert.artist_name,
        "event_date": concert.event_date.date().isoformat(),
    }


@router.get("/{setlist_id}")
def get_setlist_details(
    setlist_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    service = SetlistService(db=db)
    try:
        data = service.get_setlist(setlist_id)
        if not data:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Setlist {setlist_id} not found.")
        return data
    except SetlistApiKeyMissingError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except SetlistApiAuthError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc
    except SetlistRateLimitError as exc:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)) from exc


@router.post("/import/file", response_model=FileImportResponse)
def import_setlists_from_file(
    payload: FileImportRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    try:
        result = import_gigs_from_file(
            user_id=current_user.id,
            file_format=payload.format,
            content=payload.content,
            db=db,
            setlist_service=SetlistService(db=db),
            update_existing=payload.update_existing,
        )
    except FileImportError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    if result["awaiting_songs_ids"]:
        import_jobs.save_paused_import(
            db,
            current_user.id,
            "file_songs",
            {"status": "paused_rate_limit", "total_found": len(result["awaiting_songs_ids"])},
            payload=result["awaiting_songs_ids"],
        )
        result["resumes_automatically"] = True
    return result


@router.get("/import/job", response_model=SetlistImportJobResponse)
def get_import_job(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    return {"job": import_jobs.job_summary(import_jobs.open_job(db, current_user.id))}


@router.delete("/import/job", response_model=SetlistImportJobResponse)
def cancel_import_job(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    if not import_jobs.cancel_open_job(db, current_user.id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No paused import.")
    return {"job": None}


@router.post("/internal/resume-imports")
def resume_paused_imports(
    db: Session = Depends(get_db),
    _: None = Depends(require_worker_token),
) -> dict[str, int]:
    """Called by the worker: carries on Setlist.fm imports paused at the daily quota."""
    return import_jobs.resume_due_jobs(db)


@router.post("/internal/geocode-venues")
def geocode_gig_venues(
    limit: int = Query(default=60, ge=1, le=100),
    db: Session = Depends(get_db),
    _: None = Depends(require_worker_token),
) -> dict[str, int]:
    """Called by the worker: places gig venues on the map so distances can be shown."""
    return geocode_pending_venues(db, limit)


@router.post("/internal/backfill-artwork")
def backfill_gig_artwork(
    db: Session = Depends(get_db),
    _: None = Depends(require_worker_token),
) -> dict[str, int]:
    """Called by the worker: looks up artwork and real album names for gig scrobbles that have none."""
    counts = dict(backfill_live_artwork(db))
    album_counts = backfill_live_albums(db)
    counts["albums_updated"] = album_counts["updated"]
    return counts


@router.post("/internal/discover-sync")
def sync_gig_discovery(
    user_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
    _: None = Depends(require_worker_token),
) -> dict[str, int]:
    """Called by the worker: refreshes Ticketmaster upcoming and local gig cache."""
    return sync_discovered_gigs(db, user_id=user_id)


@router.post("/internal/followed-artists")
def upsert_spotify_followed_artists(
    payload: dict[str, Any],
    db: Session = Depends(get_db),
    _: None = Depends(require_worker_token),
) -> dict[str, int]:
    """Called by the worker: replaces or incrementally upserts cached followed Spotify artists for a user."""
    user_id = int(payload["user_id"])
    artists = payload.get("artists") or []
    replace = bool(payload.get("replace", True))
    now = utc_now()
    if replace:
        db.query(SpotifyFollowedArtist).filter(SpotifyFollowedArtist.user_id == user_id).delete()
        count = 0
        for item in artists:
            artist_id = str(item.get("id") or "").strip()
            artist_name = str(item.get("name") or "").strip()
            if not artist_id or not artist_name:
                continue
            db.add(
                SpotifyFollowedArtist(
                    user_id=user_id,
                    spotify_artist_id=artist_id[:128],
                    artist_name=artist_name[:255],
                    updated_at=now,
                )
            )
            count += 1
        db.commit()
        return {"stored": count}

    existing_by_id = {
        row.spotify_artist_id: row
        for row in db.query(SpotifyFollowedArtist).filter(SpotifyFollowedArtist.user_id == user_id).all()
    }
    count = 0
    for item in artists:
        artist_id = str(item.get("id") or "").strip()[:128]
        artist_name = str(item.get("name") or "").strip()[:255]
        if not artist_id or not artist_name:
            continue
        existing = existing_by_id.get(artist_id)
        if existing is not None:
            existing.artist_name = artist_name
            existing.updated_at = now
        else:
            row = SpotifyFollowedArtist(
                user_id=user_id,
                spotify_artist_id=artist_id,
                artist_name=artist_name,
                updated_at=now,
            )
            db.add(row)
            existing_by_id[artist_id] = row
        count += 1
    db.commit()
    return {"stored": count}


@router.post("/import")
def import_setlists_from_profile(
    payload: SetlistImportRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    username = payload.username.strip()
    try:
        result = sync_user_setlist_history(
            user_id=current_user.id,
            setlist_username=username,
            db=db,
            selected_setlist_ids=payload.setlist_ids,
        )
    except SetlistApiKeyMissingError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except SetlistApiAuthError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc
    except SetlistUserNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except SetlistRateLimitError as exc:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)) from exc
    if result.get("status") == "paused_rate_limit":
        import_jobs.save_paused_import(
            db,
            current_user.id,
            "selected" if payload.setlist_ids is not None else "profile",
            result,
            setlist_username=username,
            payload=result.get("remaining_ids"),
        )
        result["resumes_automatically"] = True
    elif result.get("status") == "completed":
        import_jobs.finish_open_job(db, current_user.id, "selected" if payload.setlist_ids is not None else "profile")
    result.pop("remaining_ids", None)
    result.pop("resume_page", None)
    return result


@router.get("/reports/venue-gigs")
def get_venue_gigs_for_report(
    venue_name: str,
    year: int | None = None,
    user_id: int | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    target_user_id = resolve_viewable_user_id(db, current_user, user_id)
    today = utc_now().date()
    today_dt = datetime(today.year, today.month, today.day)
    normalized_venue = venue_name.strip().lower()
    query = db.query(AttendedConcert).filter(
        AttendedConcert.user_id == target_user_id,
        func.lower(func.trim(AttendedConcert.venue_name)) == normalized_venue,
        AttendedConcert.event_date < today_dt,
    )
    if year is not None:
        start_dt = datetime(year, 1, 1)
        end_dt = datetime(year + 1, 1, 1)
        query = query.filter(AttendedConcert.event_date >= start_dt, AttendedConcert.event_date < end_dt)
    concerts = query.order_by(AttendedConcert.event_date.desc()).all()
    is_own = target_user_id == current_user.id
    return {
        "venue_name": venue_name,
        "year": year,
        "gigs": [
            {
                "id": c.id,
                "artist_name": c.artist_name,
                "event_date": c.event_date.strftime("%Y-%m-%d") if c.event_date else None,
                "tour_name": c.tour_name,
                "is_festival": c.is_festival,
                "festival_name": c.festival_name,
                "song_count": c.song_count,
                "ticket_price": c.ticket_price if is_own else None,
            }
            for c in concerts
        ],
    }


@router.get("/reports/costs")
def get_gig_costs_report(
    year: int | None = None,
    user_id: int | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    target_user_id = resolve_viewable_user_id(db, current_user, user_id)
    if target_user_id != current_user.id:
        return {
            "year": year,
            "total_spend": 0.0,
            "priced_gigs_count": 0,
            "total_gigs_count": 0,
            "free_gigs_count": 0,
            "average_cost": None,
            "cost_per_song": None,
            "most_expensive_gig": None,
        }
    today = utc_now().date()
    today_dt = datetime(today.year, today.month, today.day)
    query = db.query(AttendedConcert).filter(
        AttendedConcert.user_id == target_user_id,
        AttendedConcert.event_date < today_dt,
    )
    if year is not None:
        start_dt = datetime(year, 1, 1)
        end_dt = datetime(year + 1, 1, 1)
        query = query.filter(AttendedConcert.event_date >= start_dt, AttendedConcert.event_date < end_dt)
    concerts = query.all()
    total_gigs_count = len(concerts)
    priced = [c for c in concerts if c.ticket_price is not None]
    priced_gigs_count = len(priced)
    free_gigs_count = sum(1 for c in priced if c.ticket_price == 0)
    total_spend = round(sum(float(c.ticket_price or 0.0) for c in priced), 2)
    average_cost = round(total_spend / priced_gigs_count, 2) if priced_gigs_count > 0 else None
    priced_songs = sum(c.song_count or 0 for c in priced)
    cost_per_song = round(total_spend / priced_songs, 2) if priced_songs > 0 and total_spend > 0 else None

    most_expensive = None
    paid = [c for c in priced if (c.ticket_price or 0) > 0]
    if paid:
        top = max(paid, key=lambda c: float(c.ticket_price or 0.0))
        most_expensive = {
            "id": top.id,
            "artist_name": top.artist_name,
            "venue_name": top.venue_name,
            "event_date": top.event_date.strftime("%Y-%m-%d") if top.event_date else None,
            "ticket_price": top.ticket_price,
        }

    return {
        "year": year,
        "total_spend": total_spend,
        "priced_gigs_count": priced_gigs_count,
        "total_gigs_count": total_gigs_count,
        "free_gigs_count": free_gigs_count,
        "average_cost": average_cost,
        "cost_per_song": cost_per_song,
        "most_expensive_gig": most_expensive,
    }
