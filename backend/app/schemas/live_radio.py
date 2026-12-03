from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class LiveRadioStationItem(BaseModel):
    slug: str
    name: str
    group: str
    provider: str
    is_default: bool = False


class LiveRadioStationGroup(BaseModel):
    group: str
    stations: list[LiveRadioStationItem]


class LiveRadioStationsResponse(BaseModel):
    default_station_slug: str
    groups: list[LiveRadioStationGroup]


class LiveRadioFetchRequest(BaseModel):
    station_slug: str = Field(min_length=1, max_length=64)
    date: str = Field(min_length=10, max_length=10)
    start_time: str = Field(min_length=4, max_length=8)
    end_time: str = Field(min_length=4, max_length=8)


class LiveRadioTrackItem(BaseModel):
    segment_id: str
    artist: str
    title: str
    album: str | None = None
    played_at: datetime
    duration_seconds: int | None = None
    artwork_url: str | None = None
    spotify_uri: str | None = None
    station_slug: str
    station_name: str
    timestamp_estimated: bool = False
    show_title: str | None = None


class LiveRadioFetchResponse(BaseModel):
    station_slug: str
    station_name: str
    window_start_utc: datetime
    window_end_utc: datetime
    tracks: list[LiveRadioTrackItem]
    warnings: list[str] = Field(default_factory=list)


class LiveRadioScrobbleTrackInput(BaseModel):
    segment_id: str = Field(min_length=1, max_length=128)
    artist: str = Field(min_length=1, max_length=255)
    title: str = Field(min_length=1, max_length=255)
    album: str | None = Field(default=None, max_length=255)
    played_at: datetime
    duration_seconds: int | None = None
    artwork_url: str | None = None
    spotify_uri: str | None = None
    timestamp_estimated: bool = False
    show_title: str | None = None


class LiveRadioScrobbleRequest(BaseModel):
    station_slug: str = Field(min_length=1, max_length=64)
    tracks: list[LiveRadioScrobbleTrackInput]


class LiveRadioScrobbleResponse(BaseModel):
    message: str
    scrobbled_count: int
    duplicate_count: int
