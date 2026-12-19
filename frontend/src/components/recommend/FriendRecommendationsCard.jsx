import React, { useEffect, useRef, useState } from "react";
import { Link, useInRouterContext } from "react-router-dom";
import {
  fetchActiveRecommendations,
  updateRecommendationFeedback,
  updateRecommendationStatus,
} from "../../api";
import {
  buildSpotifyUrl,
  metaOf,
  parseHttps,
  ThumbDownIcon,
  ThumbUpIcon,
} from "./recommendationUtils";

const MAX_ROWS = 4;

function senderOf(rec) {
  return rec.sender_name || "A friend";
}

function Art({ rec }) {
  const image = parseHttps(rec.image_url);
  if (image) {
    return <img className="friend-recs__art" src={image.href} alt="" loading="lazy" />;
  }
  return (
    <div className="friend-recs__art" aria-hidden="true">
      {(rec.title || "?").charAt(0).toUpperCase()}
    </div>
  );
}

export default function FriendRecommendationsCard({ token }) {
  const inRouter = useInRouterContext();
  const [recommendations, setRecommendations] = useState([]);
  const [featuredId, setFeaturedId] = useState(null);
  const [showAll, setShowAll] = useState(false);
  const [busyIds, setBusyIds] = useState(() => new Set());
  const [loading, setLoading] = useState(true);
  const [replyOpen, setReplyOpen] = useState(false);
  const [replyDraft, setReplyDraft] = useState("");
  const busyRef = useRef(new Set());
  const titleRef = useRef(null);
  const focusAfterPromote = useRef(false);

  useEffect(() => {
    if (!token) return;
    fetchActiveRecommendations({ token })
      .then((data) => {
        setRecommendations(data || []);
        setFeaturedId(null);
        setLoading(false);
      })
      .catch(() => {
        setLoading(false);
      });
  }, [token]);

  useEffect(() => {
    if (focusAfterPromote.current) {
      focusAfterPromote.current = false;
      titleRef.current?.focus();
    }
  }, [featuredId]);

  if (loading) {
    return null;
  }

  if (!recommendations || recommendations.length === 0) {
    return (
      <section className="friend-recs friend-recs--compact" aria-labelledby="friend-recs-heading">
        <div className="friend-recs__head">
          <h2 className="friend-recs__title" id="friend-recs-heading">
            Recommendations
          </h2>
          <span className="friend-recs__count">0 new</span>
          {inRouter ? (
            <Link className="friend-recs__view-all" to="/friend-recommendations">
              View all
            </Link>
          ) : (
            <a className="friend-recs__view-all" href="/friend-recommendations">
              View all
            </a>
          )}
        </div>
      </section>
    );
  }

  const featured = recommendations.find((r) => r.id === featuredId) || recommendations[0];
  const others = recommendations.filter((r) => r.id !== featured.id);
  const visibleRows = showAll ? others : others.slice(0, MAX_ROWS);
  const hiddenCount = others.length - MAX_ROWS;

  const promote = (id) => {
    focusAfterPromote.current = true;
    setFeaturedId(id);
    setReplyOpen(false);
    setReplyDraft("");
  };

  const settle = async (rec, status, beforeSave) => {
    if (busyRef.current.has(rec.id)) return;
    busyRef.current.add(rec.id);
    setBusyIds(new Set(busyRef.current));
    if (beforeSave) beforeSave();
    try {
      await updateRecommendationStatus({ token, recommendationId: rec.id, status });
      setRecommendations((prev) => prev.filter((r) => r.id !== rec.id));
      setFeaturedId((prev) => (prev === rec.id ? null : prev));
    } catch {
      // Keep the pick so it is not lost; the next load will show it again.
    } finally {
      busyRef.current.delete(rec.id);
      setBusyIds(new Set(busyRef.current));
    }
  };

  const rate = async (rec, rating) => {
    if (busyRef.current.has(rec.id)) return;
    busyRef.current.add(rec.id);
    setBusyIds(new Set(busyRef.current));
    try {
      await updateRecommendationFeedback({
        token,
        recommendationId: rec.id,
        rating,
        replyNote: replyDraft.trim() ? replyDraft.trim() : undefined,
      });
      setRecommendations((prev) => prev.filter((r) => r.id !== rec.id));
      setFeaturedId((prev) => (prev === rec.id ? null : prev));
      setReplyOpen(false);
      setReplyDraft("");
    } catch {
      // Keep the pick so it is not lost.
    } finally {
      busyRef.current.delete(rec.id);
      setBusyIds(new Set(busyRef.current));
    }
  };

  const play = (rec) =>
    settle(rec, "listened", () => {
      window.open(buildSpotifyUrl(rec), "_blank", "noopener,noreferrer");
    });

  const dismiss = (rec) => settle(rec, "dismissed");

  const openVerb = (rec) => (rec.item_type === "artist" ? "Open" : "Play");

  return (
    <section className="friend-recs" aria-labelledby="friend-recs-heading">
      <div className="friend-recs__head">
        <h2 className="friend-recs__title" id="friend-recs-heading">
          Recommendations
        </h2>
        <span className="friend-recs__count">{recommendations.length} new</span>
        {inRouter ? (
          <Link className="friend-recs__view-all" to="/friend-recommendations">
            View all
          </Link>
        ) : (
          <a className="friend-recs__view-all" href="/friend-recommendations">
            View all
          </a>
        )}
      </div>

      <div className="friend-recs__featured">
        <Art rec={featured} />
        <div>
          <div className="friend-recs__who">
            <span className="friend-recs__avatar" aria-hidden="true">
              {senderOf(featured).charAt(0).toUpperCase()}
            </span>
            <span>
              <strong>{senderOf(featured)}</strong> recommends
            </span>
          </div>
          <p className="friend-recs__item-title" tabIndex={-1} ref={titleRef}>
            {featured.title}
          </p>
          <p className="friend-recs__meta">{metaOf(featured)}</p>
          {featured.note && <p className="friend-recs__note">&ldquo;{featured.note}&rdquo;</p>}
          <div className="friend-recs__actions">
            <button
              type="button"
              className="friend-recs__btn friend-recs__btn--primary"
              disabled={busyIds.has(featured.id)}
              onClick={() => play(featured)}
            >
              {openVerb(featured) === "Open" ? "Open on Spotify" : "Play on Spotify"}
            </button>
            <button
              type="button"
              className="friend-recs__btn friend-recs__btn--thumb"
              aria-label={`Thumbs up: ${featured.title}`}
              disabled={busyIds.has(featured.id)}
              onClick={() => rate(featured, "up")}
            >
              <ThumbUpIcon />
              <span>Thumbs up</span>
            </button>
            <button
              type="button"
              className="friend-recs__btn friend-recs__btn--thumb"
              aria-label={`Thumbs down: ${featured.title}`}
              disabled={busyIds.has(featured.id)}
              onClick={() => rate(featured, "down")}
            >
              <ThumbDownIcon />
              <span>Thumbs down</span>
            </button>
            <button
              type="button"
              className="friend-recs__btn friend-recs__btn--quiet"
              disabled={busyIds.has(featured.id)}
              onClick={() => setReplyOpen((v) => !v)}
            >
              {replyOpen ? "Hide reply" : "Reply"}
            </button>
            <button
              type="button"
              className="friend-recs__btn friend-recs__btn--quiet"
              disabled={busyIds.has(featured.id)}
              onClick={() => dismiss(featured)}
            >
              Not for me
            </button>
          </div>
          {replyOpen && (
            <div className="friend-recs__reply-row">
              <label htmlFor={`friend-rec-reply-${featured.id}`} className="sr-only">
                Optional reply note
              </label>
              <input
                id={`friend-rec-reply-${featured.id}`}
                type="text"
                maxLength={280}
                className="recs-reply-input"
                placeholder="Optional reply before rating..."
                value={replyDraft}
                onChange={(e) => setReplyDraft(e.target.value)}
              />
            </div>
          )}
        </div>
      </div>

      {others.length > 0 && (
        <div className="friend-recs__rest">
          <h3 className="friend-recs__rest-label">Also waiting for you</h3>
          <ul className="friend-recs__list">
            {visibleRows.map((rec) => (
              <li className="friend-recs__row" key={rec.id}>
                <Art rec={rec} />
                <button
                  type="button"
                  className="friend-recs__row-main"
                  aria-label={`Show ${senderOf(rec)}'s recommendation: ${rec.title}`}
                  onClick={() => promote(rec.id)}
                >
                  <span className="friend-recs__row-meta">
                    <strong>{senderOf(rec)}</strong> recommends
                  </span>
                  <span className="friend-recs__row-title">{rec.title}</span>
                  <span className="friend-recs__row-meta">{rec.artist_name}</span>
                </button>
                <div className="friend-recs__row-actions">
                  <button
                    type="button"
                    className="friend-recs__btn friend-recs__btn--outline"
                    aria-label={`${openVerb(rec)} ${rec.title} on Spotify`}
                    disabled={busyIds.has(rec.id)}
                    onClick={() => play(rec)}
                  >
                    {openVerb(rec)}
                  </button>
                  <button
                    type="button"
                    className="friend-recs__btn friend-recs__btn--quiet"
                    aria-label={`Not for me: ${rec.title}`}
                    disabled={busyIds.has(rec.id)}
                    onClick={() => dismiss(rec)}
                  >
                    Not for me
                  </button>
                </div>
              </li>
            ))}
          </ul>
          {hiddenCount > 0 && (
            <button
              type="button"
              className="friend-recs__more"
              onClick={() => setShowAll((value) => !value)}
            >
              {showAll ? "Show fewer" : `Show ${hiddenCount} more`}
            </button>
          )}
        </div>
      )}
    </section>
  );
}
