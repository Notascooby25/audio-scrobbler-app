from __future__ import annotations

from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.api.deps import get_current_user
from backend.app.db import Base, get_db
from backend.app.main import app
from backend.app.models import Follow, MusicRecommendation, Notification, User

engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
TestingSession = sessionmaker(bind=engine)
Base.metadata.create_all(engine)


def override_get_db():
    db = TestingSession()
    try:
        yield db
    finally:
        db.close()


client = TestClient(app)


def setup_function():
    app.dependency_overrides[get_db] = override_get_db
    db = TestingSession()
    db.query(MusicRecommendation).delete()
    db.query(Notification).delete()
    db.query(Follow).delete()
    db.query(User).delete()
    db.commit()
    db.close()


def teardown_function():
    app.dependency_overrides.clear()


def test_create_recommendation_success():
    db = TestingSession()
    u1 = User(
        spotify_user_id="user1",
        username="user1",
        display_name="Alice",
        refresh_token_cipher="test_cipher",
        is_active=True,
    )
    u2 = User(
        spotify_user_id="user2",
        username="user2",
        display_name="Bob",
        refresh_token_cipher="test_cipher",
        is_active=True,
    )
    db.add_all([u1, u2])
    db.commit()
    db.refresh(u1)
    db.refresh(u2)

    # u1 follows u2
    f = Follow(follower_id=u1.id, followee_id=u2.id)
    db.add(f)
    db.commit()
    u1_id = u1.id
    u2_id = u2.id
    db.close()

    app.dependency_overrides[get_current_user] = lambda: u1

    resp = client.post(
        "/recommendations",
        json={
            "receiver_id": u2_id,
            "item_type": "track",
            "title": "Glasgow",
            "artist_name": "The Snuts",
            "album_name": "W.L.",
            "image_url": "https://example.com/art.jpg",
            "spotify_uri": "spotify:track:12345",
            "spotify_url": "https://open.spotify.com/track/12345",
            "note": "Brilliant song!",
        },
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["title"] == "Glasgow"
    assert data["sender_id"] == u1_id
    assert data["receiver_id"] == u2_id
    assert data["status"] == "pending"

    # Notification created for u2
    db = TestingSession()
    stmt = select(Notification).where(Notification.user_id == u2_id)
    notif = db.scalars(stmt).first()
    assert notif is not None
    assert "Alice" in notif.message
    assert "Glasgow" in notif.message
    assert notif.link == "/play"
    assert notif.type == "recommendation"
    db.close()


def test_create_recommendation_rejected_when_not_following():
    db = TestingSession()
    u1 = User(
        spotify_user_id="user1",
        username="user1",
        display_name="Alice",
        refresh_token_cipher="test_cipher",
        is_active=True,
    )
    u3 = User(
        spotify_user_id="user3",
        username="user3",
        display_name="Charlie",
        refresh_token_cipher="test_cipher",
        is_active=True,
    )
    db.add_all([u1, u3])
    db.commit()
    db.refresh(u1)
    db.refresh(u3)
    db.close()

    # u1 does not follow u3
    app.dependency_overrides[get_current_user] = lambda: u1

    resp = client.post(
        "/recommendations",
        json={
            "receiver_id": u3.id,
            "item_type": "track",
            "title": "Song",
            "artist_name": "Artist",
        },
    )
    assert resp.status_code == 403


def test_active_recommendations_and_status_update():
    db = TestingSession()
    u1 = User(
        spotify_user_id="user1",
        username="user1",
        display_name="Alice",
        refresh_token_cipher="test_cipher",
        is_active=True,
    )
    u2 = User(
        spotify_user_id="user2",
        username="user2",
        display_name="Bob",
        refresh_token_cipher="test_cipher",
        is_active=True,
    )
    db.add_all([u1, u2])
    db.commit()
    db.refresh(u1)
    db.refresh(u2)

    rec = MusicRecommendation(
        sender_id=u1.id,
        receiver_id=u2.id,
        item_type="track",
        title="Always",
        artist_name="The Snuts",
        status="pending",
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    u2_id = u2.id
    rec_id = rec.id

    # u2 fetches active recommendations
    app.dependency_overrides[get_current_user] = lambda: db.get(User, u2_id)

    resp = client.get("/recommendations/active")
    assert resp.status_code == 200
    items = resp.json()
    assert len(items) == 1
    assert items[0]["id"] == rec_id
    assert items[0]["sender_name"] == "Alice"

    # u2 marks as listened
    patch_resp = client.patch(f"/recommendations/{rec_id}/status", json={"status": "listened"})
    assert patch_resp.status_code == 200
    assert patch_resp.json()["status"] == "listened"

    # now active returns 0
    resp2 = client.get("/recommendations/active")
    assert resp2.status_code == 200
    assert len(resp2.json()) == 0


def test_create_recommendation_also_sends_a_phone_push():
    db = TestingSession()
    u1 = User(spotify_user_id="p1", username="p1", display_name="Alice", refresh_token_cipher="c", is_active=True)
    u2 = User(spotify_user_id="p2", username="p2", display_name="Bob", refresh_token_cipher="c", is_active=True)
    db.add_all([u1, u2])
    db.commit()
    db.refresh(u1)
    db.refresh(u2)
    db.add(Follow(follower_id=u1.id, followee_id=u2.id))
    db.commit()
    u2_id = u2.id
    db.refresh(u1)
    db.close()
    app.dependency_overrides[get_current_user] = lambda: u1

    with patch("backend.app.api.recommendations.queue_push") as push:
        resp = client.post(
            "/recommendations",
            json={"receiver_id": u2_id, "item_type": "track", "title": "Glasgow", "artist_name": "The Snuts"},
        )

    assert resp.status_code == 201
    push.assert_called_once_with(u2_id, "Music Recommendation", "Alice recommended Glasgow by The Snuts", "/play")


def test_create_recommendation_rejects_invalid_item_type_and_empty_fields():
    db = TestingSession()
    u1 = User(spotify_user_id="v1", username="v1", display_name="Alice", refresh_token_cipher="c", is_active=True)
    u2 = User(spotify_user_id="v2", username="v2", display_name="Bob", refresh_token_cipher="c", is_active=True)
    db.add_all([u1, u2])
    db.commit()
    db.refresh(u1)
    db.refresh(u2)
    db.add(Follow(follower_id=u1.id, followee_id=u2.id))
    db.commit()
    u2_id = u2.id
    db.refresh(u1)
    db.close()
    app.dependency_overrides[get_current_user] = lambda: u1

    bad_type = client.post(
        "/recommendations",
        json={"receiver_id": u2_id, "item_type": "playlist", "title": "Mix", "artist_name": "Various"},
    )
    assert bad_type.status_code == 422

    blank_title = client.post(
        "/recommendations",
        json={"receiver_id": u2_id, "item_type": "track", "title": "   ", "artist_name": "The Snuts"},
    )
    assert blank_title.status_code == 422

    blank_artist = client.post(
        "/recommendations",
        json={"receiver_id": u2_id, "item_type": "track", "title": "Glasgow", "artist_name": ""},
    )
    assert blank_artist.status_code == 422


def test_feedback_rating_reply_and_sender_notification():
    db = TestingSession()
    u1 = User(spotify_user_id="f1", username="f1", display_name="Alice", refresh_token_cipher="c", is_active=True)
    u2 = User(spotify_user_id="f2", username="f2", display_name="Bob", refresh_token_cipher="c", is_active=True)
    u3 = User(spotify_user_id="f3", username="f3", display_name="Charlie", refresh_token_cipher="c", is_active=True)
    db.add_all([u1, u2, u3])
    db.commit()
    db.refresh(u1)
    db.refresh(u2)
    db.refresh(u3)

    rec = MusicRecommendation(
        sender_id=u1.id,
        receiver_id=u2.id,
        item_type="track",
        title="Glasgow",
        artist_name="The Snuts",
        status="pending",
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    u1_id, u2_id, u3_id, rec_id = u1.id, u2.id, u3.id, rec.id
    db.close()

    # Non-receiver (sender or third party) cannot rate
    app.dependency_overrides[get_current_user] = lambda: TestingSession().get(User, u1_id)
    assert client.patch(f"/recommendations/{rec_id}/feedback", json={"rating": "up"}).status_code == 404
    app.dependency_overrides[get_current_user] = lambda: TestingSession().get(User, u3_id)
    assert client.patch(f"/recommendations/{rec_id}/feedback", json={"rating": "up"}).status_code == 404

    # Receiver rates up + leaves reply
    app.dependency_overrides[get_current_user] = lambda: TestingSession().get(User, u2_id)
    bad = client.patch(f"/recommendations/{rec_id}/feedback", json={"rating": "sideways"})
    assert bad.status_code == 422

    with patch("backend.app.api.recommendations.queue_push") as push:
        resp = client.patch(
            f"/recommendations/{rec_id}/feedback",
            json={"rating": "up", "reply_note": "  Tune of the year!  "},
        )
    assert resp.status_code == 200
    body = resp.json()
    assert body["rating"] == "up"
    assert body["reply_note"] == "Tune of the year!"
    assert body["rated_at"] is not None
    assert body["status"] == "listened"
    assert body["sender_name"] == "Alice"
    assert body["receiver_name"] == "Bob"

    push.assert_called_once_with(
        u1_id,
        "Recommendation Feedback",
        'Bob gave a thumbs up to Glasgow: "Tune of the year!"',
        "/friend-recommendations?tab=sent",
    )

    db = TestingSession()
    notif = db.scalars(select(Notification).where(Notification.user_id == u1_id)).first()
    assert notif is not None
    assert "thumbs up" in notif.message
    assert notif.link == "/friend-recommendations?tab=sent"
    db.close()

    # Receiver can clear rating
    clear_resp = client.patch(f"/recommendations/{rec_id}/feedback", json={"rating": None})
    assert clear_resp.status_code == 200
    assert clear_resp.json()["rating"] is None
    assert clear_resp.json()["rated_at"] is None


def test_recommendation_history_and_stats():
    db = TestingSession()
    u1 = User(spotify_user_id="h1", username="h1", display_name="Alice", refresh_token_cipher="c", is_active=True)
    u2 = User(spotify_user_id="h2", username="h2", display_name="Bob", refresh_token_cipher="c", is_active=True)
    db.add_all([u1, u2])
    db.commit()
    db.refresh(u1)
    db.refresh(u2)

    recs = [
        MusicRecommendation(
            sender_id=u1.id,
            receiver_id=u2.id,
            item_type="track",
            title="Track 1",
            artist_name="Artist 1",
            status="listened",
            rating="up",
            reply_note="Banger",
        ),
        MusicRecommendation(
            sender_id=u1.id,
            receiver_id=u2.id,
            item_type="album",
            title="Album 2",
            artist_name="Artist 2",
            status="dismissed",
            rating="down",
        ),
        MusicRecommendation(
            sender_id=u1.id,
            receiver_id=u2.id,
            item_type="artist",
            title="Artist 3",
            artist_name="Artist 3",
            status="pending",
        ),
        MusicRecommendation(
            sender_id=u2.id,
            receiver_id=u1.id,
            item_type="track",
            title="Track 4",
            artist_name="Artist 4",
            status="pending",
        ),
    ]
    db.add_all(recs)
    db.commit()
    u1_id, u2_id = u1.id, u2.id
    db.close()

    # Alice checks sent history (3 sent: 1 up, 1 down, 1 unrated -> 50%)
    app.dependency_overrides[get_current_user] = lambda: TestingSession().get(User, u1_id)
    sent_resp = client.get("/recommendations/history?direction=sent")
    assert sent_resp.status_code == 200
    sent_data = sent_resp.json()
    assert sent_data["stats"] == {
        "total": 3,
        "thumbs_up": 1,
        "thumbs_down": 1,
        "unrated": 1,
        "hit_rate_pct": 50,
    }
    assert len(sent_data["items"]) == 3
    assert all(item["receiver_name"] == "Bob" for item in sent_data["items"])

    # Alice checks received history (1 received, unrated -> hit_rate_pct None)
    recv_resp = client.get("/recommendations/history?direction=received")
    assert recv_resp.status_code == 200
    recv_data = recv_resp.json()
    assert recv_data["stats"] == {
        "total": 1,
        "thumbs_up": 0,
        "thumbs_down": 0,
        "unrated": 1,
        "hit_rate_pct": None,
    }
    assert recv_data["items"][0]["sender_name"] == "Bob"

    # Bob checks received history (3 received)
    app.dependency_overrides[get_current_user] = lambda: TestingSession().get(User, u2_id)
    bob_recv = client.get("/recommendations/history?direction=received")
    assert bob_recv.status_code == 200
    assert bob_recv.json()["stats"]["total"] == 3

    # Invalid direction rejected
    assert client.get("/recommendations/history?direction=all").status_code == 422
