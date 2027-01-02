from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

NonEmptyStr255 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]


class MusicRecommendationCreate(BaseModel):
    receiver_id: int
    item_type: Literal["track", "album", "artist"]
    title: NonEmptyStr255
    artist_name: NonEmptyStr255
    album_name: str | None = Field(None, max_length=255)
    image_url: str | None = None
    spotify_uri: str | None = Field(None, max_length=255)
    spotify_url: str | None = None
    note: str | None = Field(None, max_length=280)


class MusicRecommendationStatusUpdate(BaseModel):
    status: str = Field(..., max_length=16)  # "listened", "dismissed"


class MusicRecommendationFeedbackUpdate(BaseModel):
    rating: Literal["up", "down"] | None = None
    reply_note: str | None = Field(None, max_length=280)


class MusicRecommendationResponse(BaseModel):
    id: int
    sender_id: int
    receiver_id: int
    sender_name: str | None = None
    receiver_name: str | None = None
    item_type: str
    title: str
    artist_name: str
    album_name: str | None = None
    image_url: str | None = None
    spotify_uri: str | None = None
    spotify_url: str | None = None
    note: str | None = None
    status: str
    rating: str | None = None
    reply_note: str | None = None
    rated_at: datetime | None = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class RecommendationSummaryStats(BaseModel):
    total: int
    thumbs_up: int
    thumbs_down: int
    unrated: int
    hit_rate_pct: int | None = None


class MusicRecommendationHistoryResponse(BaseModel):
    items: list[MusicRecommendationResponse]
    stats: RecommendationSummaryStats
