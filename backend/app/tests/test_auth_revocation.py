from __future__ import annotations

import jwt
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.api import auth as auth_module
from backend.app.api import deps as deps_module
from backend.app.api import jukebox as jukebox_module
from backend.app.config import settings
from backend.app.db import Base
from backend.app.main import app
from backend.app.models import User
from backend.app.services import spotify_oauth_service
from backend.app.services.auth_service import create_access_token

engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base.metadata.create_all(engine)


def _seed_user(db) -> User:
    db.query(User).delete()
    db.commit()
    user = User(
        id=1,
        spotify_user_id="sp-1",
        username="user1",
        display_name="User One",
        refresh_token_cipher="cipher",
        is_active=True,
        token_version=1,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def test_oauth_authorize_sets_httponly_cookie_and_callback_rejects_missing_or_mismatched_cookie(monkeypatch):
    full_client = TestClient(app)
    monkeypatch.setattr(auth_module, "settings", type(settings)(spotify_client_id="cid", environment="development"))
    monkeypatch.setattr(auth_module, "spotify_rate_limit_blocked_until", lambda: None)

    auth_resp = full_client.get("/auth/spotify/authorize")
    assert auth_resp.status_code == 200
    cookie_val = auth_resp.cookies.get(auth_module.OAUTH_STATE_COOKIE)
    assert cookie_val
    state = auth_resp.json()["state"]

    # Missing cookie -> 400
    no_cookie_client = TestClient(app)
    resp_missing = no_cookie_client.get(f"/auth/spotify/callback?code=abc&state={state}")
    assert resp_missing.status_code == 400

    # Mismatched cookie -> 400
    resp_wrong = no_cookie_client.get(
        f"/auth/spotify/callback?code=abc&state={state}",
        cookies={auth_module.OAUTH_STATE_COOKIE: "wrong-nonce"},
    )
    assert resp_wrong.status_code == 400

    # Matching nonce succeeds in validate_oauth_state
    spotify_oauth_service.validate_oauth_state(state, expected_nonce=cookie_val)


def test_logout_increments_token_version_and_revokes_existing_jwt():
    full_client = TestClient(app)
    db = TestingSession()
    user = _seed_user(db)
    token = create_access_token(user.id, token_version=user.token_version)

    app.dependency_overrides[deps_module.get_db] = lambda: db
    app.dependency_overrides[auth_module.get_db] = lambda: db
    app.dependency_overrides[jukebox_module.get_db] = lambda: db
    try:
        # Before logout, token works
        before = full_client.get("/users/me/settings", headers={"Authorization": f"Bearer {token}"})
        assert before.status_code == 200

        # Logout revokes token
        logout_resp = full_client.post("/auth/logout", headers={"Authorization": f"Bearer {token}"})
        assert logout_resp.status_code == 200
        db.refresh(user)
        assert user.token_version == 2

        # Old token is now rejected on standard routes and jukebox routes
        after = full_client.get("/users/me/settings", headers={"Authorization": f"Bearer {token}"})
        assert after.status_code == 401
        jukebox_after = full_client.get("/jukebox/car-menu", headers={"Authorization": f"Bearer {token}"})
        assert jukebox_after.status_code == 401

        # New token with updated version works
        new_token = create_access_token(user.id, token_version=user.token_version)
        after_new = full_client.get("/users/me/settings", headers={"Authorization": f"Bearer {new_token}"})
        assert after_new.status_code == 200
    finally:
        app.dependency_overrides.clear()
        db.close()


def test_legacy_jwt_without_tv_claim_works_until_logout():
    full_client = TestClient(app)
    db = TestingSession()
    user = _seed_user(db)
    legacy_token = jwt.encode({"sub": str(user.id)}, settings.jwt_secret, algorithm="HS256")

    app.dependency_overrides[deps_module.get_db] = lambda: db
    app.dependency_overrides[auth_module.get_db] = lambda: db
    try:
        resp_ok = full_client.get("/users/me/settings", headers={"Authorization": f"Bearer {legacy_token}"})
        assert resp_ok.status_code == 200

        full_client.post("/auth/logout", headers={"Authorization": f"Bearer {legacy_token}"})
        resp_revoked = full_client.get("/users/me/settings", headers={"Authorization": f"Bearer {legacy_token}"})
        assert resp_revoked.status_code == 401
    finally:
        app.dependency_overrides.clear()
        db.close()
