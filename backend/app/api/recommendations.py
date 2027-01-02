from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session, aliased

from ..api.deps import get_current_user
from ..datetime_utils import utc_now
from ..db import get_db
from ..models import Follow, MusicRecommendation, Notification, User
from ..schemas.recommendations import (
    MusicRecommendationCreate,
    MusicRecommendationFeedbackUpdate,
    MusicRecommendationHistoryResponse,
    MusicRecommendationResponse,
    MusicRecommendationStatusUpdate,
    RecommendationSummaryStats,
)
from ..services.push_service import queue_push

router = APIRouter(prefix="/recommendations", tags=["recommendations"])


def _display_name(user: User | None) -> str:
    if not user:
        return "A friend"
    return user.display_name or user.username or "A friend"


def _build_feedback_message(
    receiver_name: str,
    title: str,
    rating: str | None,
    reply_note: str | None,
    rating_changed: bool,
    reply_changed: bool,
) -> str | None:
    if rating_changed and rating in ("up", "down"):
        verb = "gave a thumbs up to" if rating == "up" else "gave a thumbs down to"
        if reply_changed and reply_note:
            return f'{receiver_name} {verb} {title}: "{reply_note}"'
        return f"{receiver_name} {verb} {title}"
    if reply_changed and reply_note:
        return f'{receiver_name} replied to {title}: "{reply_note}"'
    return None


@router.post("", response_model=MusicRecommendationResponse, status_code=status.HTTP_201_CREATED)
def create_recommendation(
    payload: MusicRecommendationCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    if payload.receiver_id == current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot recommend music to yourself",
        )

    # Check receiver exists
    receiver = db.get(User, payload.receiver_id)
    if not receiver or not receiver.is_active:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    # Check follow relationship: sender must follow receiver
    follow_stmt = select(Follow).where(
        Follow.follower_id == current_user.id,
        Follow.followee_id == payload.receiver_id,
    )
    is_following = db.scalars(follow_stmt).first()
    if not is_following:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only recommend music to users you follow",
        )

    rec = MusicRecommendation(
        sender_id=current_user.id,
        receiver_id=payload.receiver_id,
        item_type=payload.item_type,
        title=payload.title,
        artist_name=payload.artist_name,
        album_name=payload.album_name,
        image_url=payload.image_url,
        spotify_uri=payload.spotify_uri,
        spotify_url=payload.spotify_url,
        note=payload.note,
        status="pending",
    )
    db.add(rec)

    sender_name = _display_name(current_user)
    message = f"{sender_name} recommended {payload.title} by {payload.artist_name}"
    notif = Notification(
        user_id=payload.receiver_id,
        title="Music Recommendation",
        message=message,
        type="recommendation",
        link="/play",
    )
    db.add(notif)
    db.commit()
    queue_push(payload.receiver_id, "Music Recommendation", message, "/play")
    db.refresh(rec)

    response_data = MusicRecommendationResponse.model_validate(rec)
    response_data.sender_name = sender_name
    response_data.receiver_name = _display_name(receiver)
    return response_data


@router.get("/active", response_model=list[MusicRecommendationResponse])
def get_active_recommendations(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    stmt = (
        select(MusicRecommendation, User.display_name, User.username)
        .join(User, User.id == MusicRecommendation.sender_id)
        .where(
            MusicRecommendation.receiver_id == current_user.id,
            MusicRecommendation.status == "pending",
        )
        .order_by(MusicRecommendation.created_at.desc())
    )
    results = db.execute(stmt).all()

    output = []
    for rec, disp_name, uname in results:
        item = MusicRecommendationResponse.model_validate(rec)
        item.sender_name = disp_name or uname or "A friend"
        item.receiver_name = _display_name(current_user)
        output.append(item)
    return output


@router.get("/history", response_model=MusicRecommendationHistoryResponse)
def get_recommendation_history(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    direction: Annotated[Literal["received", "sent"], Query()] = "received",
):
    sender_user = aliased(User)
    receiver_user = aliased(User)

    filter_col = (
        MusicRecommendation.receiver_id == current_user.id
        if direction == "received"
        else MusicRecommendation.sender_id == current_user.id
    )

    stmt = (
        select(
            MusicRecommendation,
            sender_user.display_name,
            sender_user.username,
            receiver_user.display_name,
            receiver_user.username,
        )
        .join(sender_user, sender_user.id == MusicRecommendation.sender_id)
        .join(receiver_user, receiver_user.id == MusicRecommendation.receiver_id)
        .where(filter_col)
        .order_by(MusicRecommendation.created_at.desc())
    )
    rows = db.execute(stmt).all()

    items: list[MusicRecommendationResponse] = []
    thumbs_up = 0
    thumbs_down = 0
    unrated = 0

    for rec, s_disp, s_user, r_disp, r_user in rows:
        item = MusicRecommendationResponse.model_validate(rec)
        item.sender_name = s_disp or s_user or "A friend"
        item.receiver_name = r_disp or r_user or "A friend"
        items.append(item)

        if rec.rating == "up":
            thumbs_up += 1
        elif rec.rating == "down":
            thumbs_down += 1
        else:
            unrated += 1

    rated_count = thumbs_up + thumbs_down
    hit_rate_pct = round((thumbs_up / rated_count) * 100) if rated_count > 0 else None

    return MusicRecommendationHistoryResponse(
        items=items,
        stats=RecommendationSummaryStats(
            total=len(items),
            thumbs_up=thumbs_up,
            thumbs_down=thumbs_down,
            unrated=unrated,
            hit_rate_pct=hit_rate_pct,
        ),
    )


@router.patch("/{recommendation_id}/status", response_model=MusicRecommendationResponse)
def update_recommendation_status(
    recommendation_id: int,
    payload: MusicRecommendationStatusUpdate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    if payload.status not in ("listened", "dismissed"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Status must be either 'listened' or 'dismissed'",
        )

    rec = db.get(MusicRecommendation, recommendation_id)
    if not rec or rec.receiver_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Recommendation not found",
        )

    rec.status = payload.status
    db.commit()
    db.refresh(rec)

    sender = db.get(User, rec.sender_id)
    response_data = MusicRecommendationResponse.model_validate(rec)
    response_data.sender_name = (sender.display_name or sender.username) if sender else None
    response_data.receiver_name = _display_name(current_user)
    return response_data


@router.patch("/{recommendation_id}/feedback", response_model=MusicRecommendationResponse)
def update_recommendation_feedback(
    recommendation_id: int,
    payload: MusicRecommendationFeedbackUpdate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    rec = db.get(MusicRecommendation, recommendation_id)
    if not rec or rec.receiver_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Recommendation not found",
        )

    prev_rating = rec.rating
    prev_reply = rec.reply_note

    if "rating" in payload.model_fields_set:
        rec.rating = payload.rating
        rec.rated_at = utc_now() if payload.rating is not None else None
        if payload.rating is not None and rec.status == "pending":
            rec.status = "listened"

    if "reply_note" in payload.model_fields_set:
        cleaned = payload.reply_note.strip() if payload.reply_note is not None else None
        rec.reply_note = cleaned or None

    rating_changed = rec.rating != prev_rating and rec.rating is not None
    reply_changed = rec.reply_note != prev_reply and rec.reply_note is not None

    receiver_name = _display_name(current_user)
    notif_msg = _build_feedback_message(
        receiver_name=receiver_name,
        title=rec.title,
        rating=rec.rating,
        reply_note=rec.reply_note,
        rating_changed=rating_changed,
        reply_changed=reply_changed,
    )
    if notif_msg:
        notif = Notification(
            user_id=rec.sender_id,
            title="Recommendation Feedback",
            message=notif_msg,
            type="recommendation",
            link="/friend-recommendations?tab=sent",
        )
        db.add(notif)

    db.commit()
    if notif_msg:
        queue_push(
            rec.sender_id,
            "Recommendation Feedback",
            notif_msg,
            "/friend-recommendations?tab=sent",
        )
    db.refresh(rec)

    sender = db.get(User, rec.sender_id)
    response_data = MusicRecommendationResponse.model_validate(rec)
    response_data.sender_name = _display_name(sender)
    response_data.receiver_name = receiver_name
    return response_data
