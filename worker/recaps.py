import json
import logging
import os
from datetime import datetime, timedelta, timezone
from sqlalchemy import create_engine, Column, func, Boolean, DateTime, Integer, String, Text
from sqlalchemy.orm import declarative_base, sessionmaker

from pywebpush import webpush, WebPushException

logger = logging.getLogger(__name__)

Base = declarative_base()

class UserPreferences(Base):
    __tablename__ = "user_preferences"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, nullable=False)
    notify_recaps = Column(Boolean, default=False)
    recap_frequency = Column(String, default="weekly")
    friend_digest_enabled = Column(Boolean, default=False)

class ListeningEvent(Base):
    __tablename__ = "listening_events"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, nullable=False)
    artist_name = Column(String, nullable=False)
    played_at = Column(DateTime, nullable=False)

def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Notification(Base):
    __tablename__ = "notifications"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, nullable=False)
    title = Column(String, nullable=False)
    message = Column(Text, nullable=False)
    type = Column(String, nullable=False, default="general")
    link = Column(String, nullable=True)
    is_read = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, default=_utc_now)


class PushSubscription(Base):
    __tablename__ = "push_subscriptions"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, nullable=False)
    endpoint = Column(Text, nullable=False)
    p256dh = Column(String, nullable=False)
    auth = Column(String, nullable=False)

database_url = os.environ.get("DATABASE_URL", "")
vapid_private_key = os.environ.get("VAPID_PRIVATE_KEY", "")
vapid_subject = os.environ.get("VAPID_SUBJECT", "").strip() or "mailto:admin@example.com"

# HTTP statuses a push service returns when a device registration is permanently gone.
EXPIRED_PUSH_STATUS_CODES = (404, 410)

def generate_recaps():
    logger.info("Starting scheduled recaps generation...")
    today = datetime.now(timezone.utc)
    is_monday = today.weekday() == 0
    is_first = today.day == 1
    
    engine = create_engine(database_url)
    Session = sessionmaker(bind=engine)
    db = Session()
    try:
        users_prefs = db.query(UserPreferences).filter(UserPreferences.notify_recaps == True).all()
        
        for pref in users_prefs:
            generate = False
            start_date = today
            title = ""
            
            if pref.recap_frequency == "daily":
                generate = True
                start_date = today - timedelta(days=1)
                title = "Daily Recap"
            elif pref.recap_frequency == "weekly" and is_monday:
                generate = True
                start_date = today - timedelta(days=7)
                title = "Weekly Recap"
            elif pref.recap_frequency == "monthly" and is_first:
                generate = True
                start_date = today.replace(day=1) - timedelta(days=1)
                start_date = start_date.replace(day=1)
                title = "Monthly Recap"
                
            if not generate:
                continue
                
            # Calculate stats
            total_scrobbles = db.query(func.count(ListeningEvent.id)).filter(
                ListeningEvent.user_id == pref.user_id,
                ListeningEvent.played_at >= start_date,
                ListeningEvent.played_at < today
            ).scalar() or 0
            
            if total_scrobbles == 0:
                continue # Skip recap if they didn't listen to anything!
                
            # Get top artist
            top_artist_result = db.query(ListeningEvent.artist_name, func.count(ListeningEvent.id).label('c')).filter(
                ListeningEvent.user_id == pref.user_id,
                ListeningEvent.played_at >= start_date,
                ListeningEvent.played_at < today
            ).group_by(ListeningEvent.artist_name).order_by(func.count(ListeningEvent.id).desc()).first()
            
            top_artist = top_artist_result[0] if top_artist_result else "Unknown"
            
            message = f"You listened to {total_scrobbles} tracks! Your top artist was {top_artist}."
            
            # Save notification
            notif = Notification(
                user_id=pref.user_id,
                title=title,
                message=message,
                type="recap"
            )
            db.add(notif)
            db.commit()
            
            # Send WebPush
            if vapid_private_key:
                subs = db.query(PushSubscription).filter(PushSubscription.user_id == pref.user_id).all()
                for sub in subs:
                    try:
                        webpush(
                            subscription_info={
                                'endpoint': sub.endpoint,
                                'keys': {'p256dh': sub.p256dh, 'auth': sub.auth}
                            },
                            data=json.dumps({
                                'title': title,
                                'body': message,
                                'url': '/settings?tab=notifications'
                            }),
                            vapid_private_key=vapid_private_key,
                            vapid_claims={"sub": vapid_subject}
                        )
                    except WebPushException as e:
                        logger.error(f"Failed to send webpush to user {pref.user_id}: {e}")
                        status_code = getattr(getattr(e, "response", None), "status_code", None)
                        if status_code in EXPIRED_PUSH_STATUS_CODES:
                            # The push service says this device is gone; stop retrying it.
                            db.delete(sub)
                            db.commit()
            
        logger.info("Recaps generation completed successfully.")
    except Exception:
        logger.exception("Error generating recaps")
    finally:
        db.close()
        engine.dispose()


class UserFollow(Base):
    __tablename__ = "user_follows"
    id = Column(Integer, primary_key=True)
    follower_id = Column(Integer, nullable=False)
    followed_id = Column(Integer, nullable=False)


class UserAccount(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    display_name = Column(String, nullable=False)
    username = Column(String, nullable=False)
    is_active = Column(Boolean, default=True)


def generate_friend_digests() -> None:
    """Send weekly friend activity digest notifications to opted-in users."""
    db_url = os.environ.get("DATABASE_URL") or database_url
    if not db_url:
        return
    engine = create_engine(db_url)
    Session = sessionmaker(bind=engine)
    db = Session()
    try:
        now = _utc_now()
        cutoff = now - timedelta(days=7)
        recent_cutoff = now - timedelta(days=6)
        opted_in = (
            db.query(UserPreferences)
            .filter(UserPreferences.friend_digest_enabled.is_(True))
            .all()
        )
        for pref in opted_in:
            already_sent = (
                db.query(Notification.id)
                .filter(
                    Notification.user_id == pref.user_id,
                    Notification.type == "friend_digest",
                    Notification.created_at >= recent_cutoff,
                )
                .first()
            )
            if already_sent:
                continue
            follows = (
                db.query(UserFollow.followed_id)
                .filter(UserFollow.follower_id == pref.user_id)
                .all()
            )
            followed_ids = [f.followed_id for f in follows]
            if not followed_ids:
                continue
            summaries: list[str] = []
            for fid in followed_ids[:5]:
                friend = (
                    db.query(UserAccount)
                    .filter(UserAccount.id == fid, UserAccount.is_active.is_(True))
                    .first()
                )
                if not friend:
                    continue
                top_artist = (
                    db.query(
                        ListeningEvent.artist_name,
                        func.count(ListeningEvent.id).label("cnt"),
                    )
                    .filter(
                        ListeningEvent.user_id == fid,
                        ListeningEvent.played_at >= cutoff,
                        ListeningEvent.artist_name.isnot(None),
                    )
                    .group_by(ListeningEvent.artist_name)
                    .order_by(func.count(ListeningEvent.id).desc())
                    .first()
                )
                if top_artist:
                    summaries.append(f"{friend.display_name}: {top_artist[0]} ({top_artist[1]} plays)")
            if not summaries:
                continue
            title = "Weekly Friend Activity Digest"
            body = "This week your friends were listening to: " + "; ".join(summaries) + "."
            notif = Notification(
                user_id=pref.user_id,
                title=title,
                message=body,
                type="friend_digest",
                link="/following",
                is_read=False,
                created_at=now,
            )
            db.add(notif)
            db.commit()

            if vapid_private_key:
                subs = db.query(PushSubscription).filter(PushSubscription.user_id == pref.user_id).all()
                for sub in subs:
                    try:
                        webpush(
                            subscription_info={
                                "endpoint": sub.endpoint,
                                "keys": {"p256dh": sub.p256dh, "auth": sub.auth},
                            },
                            data=json.dumps({
                                "title": title,
                                "body": body,
                                "url": "/following",
                            }),
                            vapid_private_key=vapid_private_key,
                            vapid_claims={"sub": vapid_subject},
                        )
                    except WebPushException as exc:
                        logger.error("Failed to send friend digest webpush to user %s: %s", pref.user_id, exc)
                        status_code = getattr(getattr(exc, "response", None), "status_code", None)
                        if status_code in EXPIRED_PUSH_STATUS_CODES:
                            db.delete(sub)
                            db.commit()
    except Exception:
        logger.exception("Friend digest generation failed")
    finally:
        db.close()
        engine.dispose()
