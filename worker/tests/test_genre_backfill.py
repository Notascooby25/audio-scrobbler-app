from __future__ import annotations

import pytest
import requests

import spotify_ingestion
from musicbrainz import MusicBrainzUnavailableError
from spotify_ingestion import (
    MAX_GENRE_LOOKUPS_PER_RUN,
    MAX_MUSICBRAINZ_LOOKUPS_PER_RUN,
    backfill_artist_genres,
)


@pytest.fixture
def backend(monkeypatch):
    """Stands in for the backend's two genre-cache endpoints and records what is saved."""
    state = {"pending": [], "limit": None, "saved": []}

    def fake_pending(backend_url, worker_token, limit):
        state["limit"] = limit
        return state["pending"][:limit]

    def fake_submit(backend_url, worker_token, items):
        state["saved"].extend(items)

    monkeypatch.setattr(spotify_ingestion, "fetch_pending_genre_artist_ids", fake_pending)
    monkeypatch.setattr(spotify_ingestion, "submit_genre_cache_with_retries", fake_submit)
    return state


class FakeMusicBrainz:
    """Answers genre lookups from a dict of artist id -> genres. An Exception value is raised instead."""

    def __init__(self, answers: dict[str, object] | None = None):
        self.answers = answers or {}
        self.requested: list[tuple[str, str | None]] = []

    def lookup_genres(self, spotify_artist_id: str, artist_name: str | None) -> list[str]:
        self.requested.append((spotify_artist_id, artist_name))
        answer = self.answers.get(spotify_artist_id, [])
        if isinstance(answer, Exception):
            raise answer
        return answer  # type: ignore[return-value]


def _counts(stats: dict[str, int]) -> dict[str, int]:
    return {key: stats[key] for key in ("processed", "resolved", "failures")}


def _pending(*artist_ids: str) -> list[dict[str, object]]:
    return [{"artist_spotify_id": artist_id, "artist_name": f"Artist {artist_id}"} for artist_id in artist_ids]


def _run(musicbrainz=None, **kwargs):
    return backfill_artist_genres("http://backend", "token", musicbrainz=musicbrainz, **kwargs)


def test_musicbrainz_only_backfill_saves_cleaned_genres_and_never_calls_spotify(backend, monkeypatch):
    backend["pending"] = _pending("a1")
    musicbrainz = FakeMusicBrainz({"a1": ["indie rock", " shoegaze ", "indie rock", "", 7]})

    def fail_if_network_called(*args, **kwargs):
        raise AssertionError("genre backfill must not contact Spotify or any unmocked HTTP endpoint")

    monkeypatch.setattr(requests, "get", fail_if_network_called)
    monkeypatch.setattr(requests, "post", fail_if_network_called)

    stats = _run(musicbrainz=musicbrainz)

    assert musicbrainz.requested == [("a1", "Artist a1")]
    assert backend["saved"] == [{"artist_spotify_id": "a1", "genres": ["indie rock", "shoegaze"]}]
    assert _counts(stats) == {"processed": 1, "resolved": 1, "failures": 0}
    assert (stats["from_spotify"], stats["from_musicbrainz"]) == (0, 1)


def test_empty_musicbrainz_answer_saves_empty_genres_so_queue_does_not_jam(backend):
    backend["pending"] = _pending("a1", "a2")
    musicbrainz = FakeMusicBrainz({"a1": ["ambient"], "a2": []})

    stats = _run(musicbrainz=musicbrainz)

    assert backend["saved"] == [
        {"artist_spotify_id": "a1", "genres": ["ambient"]},
        {"artist_spotify_id": "a2", "genres": []},
    ]
    assert _counts(stats) == {"processed": 2, "resolved": 2, "failures": 0}
    assert stats["from_musicbrainz"] == 1


def test_musicbrainz_outage_does_not_poison_cache_with_empty_genres_and_stops_run(backend):
    backend["pending"] = _pending("a1", "a2", "a3")
    musicbrainz = FakeMusicBrainz(
        {
            "a1": ["folk"],
            "a2": MusicBrainzUnavailableError("HTTP 503"),
            "a3": ["rock"],
        }
    )

    stats = _run(musicbrainz=musicbrainz)

    assert [artist_id for artist_id, _ in musicbrainz.requested] == ["a1", "a2"]
    # a1 is saved, but a2 (503) and a3 (not yet queried) remain uncached for a future run.
    assert backend["saved"] == [{"artist_spotify_id": "a1", "genres": ["folk"]}]
    assert _counts(stats) == {"processed": 2, "resolved": 1, "failures": 1}


def test_run_is_capped_at_max_musicbrainz_lookups_per_run(backend):
    count = MAX_MUSICBRAINZ_LOOKUPS_PER_RUN + 4
    names = [f"a{n}" for n in range(count)]
    backend["pending"] = _pending(*names)
    musicbrainz = FakeMusicBrainz({name: ["rock"] for name in names})

    stats = _run(musicbrainz=musicbrainz, max_items=500)

    assert backend["limit"] == MAX_GENRE_LOOKUPS_PER_RUN
    assert len(musicbrainz.requested) == MAX_MUSICBRAINZ_LOOKUPS_PER_RUN
    assert len(backend["saved"]) == MAX_MUSICBRAINZ_LOOKUPS_PER_RUN
    assert stats["resolved"] == MAX_MUSICBRAINZ_LOOKUPS_PER_RUN


def test_nothing_pending_makes_no_musicbrainz_calls(backend):
    musicbrainz = FakeMusicBrainz({})

    stats = _run(musicbrainz=musicbrainz)

    assert musicbrainz.requested == []
    assert backend["saved"] == []
    assert _counts(stats) == {"processed": 0, "resolved": 0, "failures": 0}


def test_without_musicbrainz_client_nothing_is_fetched_or_saved(backend):
    backend["pending"] = _pending("a1")

    stats = _run(musicbrainz=None)

    assert backend["limit"] is None
    assert backend["saved"] == []
    assert _counts(stats) == {"processed": 0, "resolved": 0, "failures": 0}
