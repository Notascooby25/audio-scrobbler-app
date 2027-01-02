from __future__ import annotations

from datetime import datetime
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.api.deps import get_current_user
from backend.app.db import Base, get_db
from backend.app.main import app
from backend.app.models import User, YearReview
from backend.app.services import wrapped_service

engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
TestingSession = sessionmaker(bind=engine, autoflush=False)
Base.metadata.create_all(engine)
client = TestClient(app)


def _override_db():
    db = TestingSession()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture(autouse=True)
def _setup():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=1)
    db = TestingSession()
    db.add(
        User(
            id=1,
            spotify_user_id="s1",
            username="u1",
            display_name="Andy",
            refresh_token_cipher="x",
            is_active=True,
        )
    )
    db.add(
        User(
            id=2,
            spotify_user_id="s2",
            username="u2",
            display_name="Sam",
            refresh_token_cipher="x",
            is_active=True,
        )
    )
    db.commit()
    db.close()
    yield
    app.dependency_overrides.clear()


def _row(user_id=1, year=2026, stage="unlock", is_sample=False, share_token=None):
    db = TestingSession()
    now = datetime(2026, 12, 31, 18, 0)
    db.add(
        YearReview(
            user_id=user_id,
            year=year,
            stage=stage,
            format_version=1,
            data={
                "year": year,
                "date_from": f"{year}-01-01",
                "date_to": f"{year}-12-31",
                "music": {"top_artists": [{"name": "Artist A", "plays": 9}]},
                "gigs": None,
                "changed": [],
            },
            is_sample=is_sample,
            window_start=now,
            window_end=now,
            generated_at=now,
            share_token=share_token,
        )
    )
    db.commit()
    db.close()


def test_share_and_public_read_without_auth():
    _row()
    res = client.post("/year-reviews/2026/share")
    assert res.status_code == 200
    token = res.json()["share_token"]
    assert len(token) >= 20

    # Idempotent: calling again returns the same token.
    assert client.post("/year-reviews/2026/share").json()["share_token"] == token

    # List and detail reflect is_shared=True.
    assert client.get("/year-reviews").json()["years"][0]["is_shared"] is True
    assert client.get("/year-reviews/2026").json()["is_shared"] is True

    # Public endpoint works with no auth override.
    app.dependency_overrides.pop(get_current_user, None)
    shared = client.get(f"/year-reviews/shared/{token}")
    assert shared.status_code == 200
    body = shared.json()
    assert body["year"] == 2026
    assert body["owner_name"] == "Andy"
    assert body["is_shared"] is True
    assert body["data"]["music"]["top_artists"][0]["name"] == "Artist A"


def test_revoke_share_invalidates_link_and_allows_reshare():
    _row()
    token = client.post("/year-reviews/2026/share").json()["share_token"]

    revoke = client.delete("/year-reviews/2026/share")
    assert revoke.status_code == 204
    assert client.get(f"/year-reviews/shared/{token}").status_code == 404
    assert client.get("/year-reviews").json()["years"][0]["is_shared"] is False

    new_token = client.post("/year-reviews/2026/share").json()["share_token"]
    assert new_token != token
    assert client.get(f"/year-reviews/shared/{new_token}").status_code == 200


def test_cannot_share_other_users_or_sample_reviews():
    _row(user_id=2, year=2026)
    assert client.post("/year-reviews/2026/share").status_code == 404
    assert client.delete("/year-reviews/2026/share").status_code == 404

    _row(user_id=1, year=2025, stage="final", is_sample=True)
    with patch.object(wrapped_service, "early_access_ids", lambda: [1]):
        assert client.post("/year-reviews/2025/share").status_code == 400


def test_unknown_share_token_returns_404():
    assert client.get("/year-reviews/shared/does-not-exist").status_code == 404


def test_stage_upgrade_preserves_existing_share_token():
    _row(year=2026, stage="unlock", share_token="tok-existing")
    _row(year=2026, stage="final", share_token=None)

    res = client.post("/year-reviews/2026/share")
    assert res.status_code == 200
    assert res.json()["share_token"] == "tok-existing"

    shared = client.get("/year-reviews/shared/tok-existing")
    assert shared.status_code == 200
    assert shared.json()["stage"] == "final"

    assert client.delete("/year-reviews/2026/share").status_code == 204
    assert client.get("/year-reviews/shared/tok-existing").status_code == 404
