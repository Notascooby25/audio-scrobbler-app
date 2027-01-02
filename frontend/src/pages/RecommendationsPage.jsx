import React, { useEffect, useState } from "react";
import { Navigate, useSearchParams } from "react-router-dom";
import {
  fetchRecommendationHistory,
  updateRecommendationFeedback,
  updateRecommendationStatus,
} from "../api";
import { readSession } from "../session";
import {
  buildSpotifyUrl,
  metaOf,
  parseHttps,
  ThumbDownIcon,
  ThumbUpIcon,
} from "../components/recommend/recommendationUtils";

function formatShortDate(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  return d.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
}

function statusLabel(status) {
  if (status === "listened") return "Listened";
  if (status === "dismissed") return "Passed";
  return "New";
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

export default function RecommendationsPage() {
  const session = readSession();
  const [searchParams, setSearchParams] = useSearchParams();
  const tabParam = searchParams.get("tab") === "sent" ? "sent" : "received";

  const [items, setItems] = useState([]);
  const [stats, setStats] = useState({
    total: 0,
    thumbs_up: 0,
    thumbs_down: 0,
    unrated: 0,
    hit_rate_pct: null,
  });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [busyIds, setBusyIds] = useState(() => new Set());
  const [editingReplyId, setEditingReplyId] = useState(null);
  const [replyDraft, setReplyDraft] = useState("");

  useEffect(() => {
    if (!session?.accessToken) return;
    let cancelled = false;
    setLoading(true);
    setError("");
    fetchRecommendationHistory({ token: session.accessToken, direction: tabParam })
      .then((data) => {
        if (cancelled) return;
        setItems(data?.items || []);
        setStats(
          data?.stats || {
            total: 0,
            thumbs_up: 0,
            thumbs_down: 0,
            unrated: 0,
            hit_rate_pct: null,
          }
        );
        setLoading(false);
      })
      .catch((err) => {
        if (cancelled) return;
        setError(err.message || "Could not load recommendations");
        setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [session?.accessToken, tabParam]);

  if (!session?.accessToken) {
    return <Navigate to="/connect" replace />;
  }

  const switchTab = (nextTab) => {
    setEditingReplyId(null);
    setReplyDraft("");
    setSearchParams({ tab: nextTab });
  };

  const recomputeStats = (nextItems) => {
    let thumbs_up = 0;
    let thumbs_down = 0;
    let unrated = 0;
    for (const item of nextItems) {
      if (item.rating === "up") thumbs_up += 1;
      else if (item.rating === "down") thumbs_down += 1;
      else unrated += 1;
    }
    const rated = thumbs_up + thumbs_down;
    setStats({
      total: nextItems.length,
      thumbs_up,
      thumbs_down,
      unrated,
      hit_rate_pct: rated > 0 ? Math.round((thumbs_up / rated) * 100) : null,
    });
  };

  const setBusy = (id, busy) => {
    setBusyIds((prev) => {
      const next = new Set(prev);
      if (busy) next.add(id);
      else next.delete(id);
      return next;
    });
  };

  const handlePlay = async (rec) => {
    window.open(buildSpotifyUrl(rec), "_blank", "noopener,noreferrer");
    if (tabParam !== "received" || rec.status !== "pending") return;
    setBusy(rec.id, true);
    try {
      const updated = await updateRecommendationStatus({
        token: session.accessToken,
        recommendationId: rec.id,
        status: "listened",
      });
      setItems((prev) => prev.map((item) => (item.id === rec.id ? updated : item)));
    } catch {
      // Non-blocking: Spotify already opened.
    } finally {
      setBusy(rec.id, false);
    }
  };

  const handleRate = async (rec, nextRating) => {
    const targetRating = rec.rating === nextRating ? null : nextRating;
    setBusy(rec.id, true);
    setError("");
    try {
      const updated = await updateRecommendationFeedback({
        token: session.accessToken,
        recommendationId: rec.id,
        rating: targetRating,
      });
      setItems((prev) => {
        const next = prev.map((item) => (item.id === rec.id ? updated : item));
        recomputeStats(next);
        return next;
      });
    } catch (err) {
      setError(err.message || "Could not save rating");
    } finally {
      setBusy(rec.id, false);
    }
  };

  const startReply = (rec) => {
    setEditingReplyId(rec.id);
    setReplyDraft(rec.reply_note || "");
  };

  const saveReply = async (rec) => {
    setBusy(rec.id, true);
    setError("");
    try {
      const updated = await updateRecommendationFeedback({
        token: session.accessToken,
        recommendationId: rec.id,
        replyNote: replyDraft,
      });
      setItems((prev) => prev.map((item) => (item.id === rec.id ? updated : item)));
      setEditingReplyId(null);
      setReplyDraft("");
    } catch (err) {
      setError(err.message || "Could not save reply");
    } finally {
      setBusy(rec.id, false);
    }
  };

  return (
    <div className="page-container">
      <header className="page-header">
        <p className="page-eyebrow">Friend recommendations</p>
        <h1 className="page-title">Recommendations</h1>
        <p className="page-subtitle">
          {tabParam === "received"
            ? "Every song, album, or artist a friend has recommended to you."
            : "Track the picks you have sent and see how they landed."}
        </p>
      </header>

      <div className="recs-history-tabs" role="tablist" aria-label="Recommendation direction">
        <button
          type="button"
          role="tab"
          aria-selected={tabParam === "received"}
          className={`recs-history-tab ${tabParam === "received" ? "recs-history-tab--active" : ""}`}
          onClick={() => switchTab("received")}
        >
          Received
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tabParam === "sent"}
          className={`recs-history-tab ${tabParam === "sent" ? "recs-history-tab--active" : ""}`}
          onClick={() => switchTab("sent")}
        >
          Sent
        </button>
      </div>

      <section className="recs-stats-grid" aria-label="Recommendation summary">
        <div className="recs-stat-card">
          <span className="recs-stat-label">Total {tabParam}</span>
          <strong className="recs-stat-value">{stats.total}</strong>
        </div>
        <div className="recs-stat-card">
          <span className="recs-stat-label">Thumbs up</span>
          <strong className="recs-stat-value">{stats.thumbs_up}</strong>
        </div>
        <div className="recs-stat-card">
          <span className="recs-stat-label">Thumbs down</span>
          <strong className="recs-stat-value">{stats.thumbs_down}</strong>
        </div>
        <div className="recs-stat-card">
          <span className="recs-stat-label">Hit rate</span>
          <strong className="recs-stat-value">
            {stats.hit_rate_pct === null ? "—" : `${stats.hit_rate_pct}%`}
          </strong>
        </div>
      </section>

      {error && (
        <div className="recs-history-error" role="alert">
          {error}
        </div>
      )}

      {loading ? (
        <p className="recs-history-empty">Loading recommendations...</p>
      ) : items.length === 0 ? (
        <div className="recs-history-empty-card">
          <p>
            {tabParam === "received"
              ? "No one has sent you a recommendation yet."
              : "You have not sent any recommendations yet."}
          </p>
        </div>
      ) : (
        <ul className="recs-history-list">
          {items.map((rec) => {
            const person =
              tabParam === "received"
                ? `From ${rec.sender_name || "A friend"}`
                : `To ${rec.receiver_name || "A friend"}`;
            const isEditing = editingReplyId === rec.id;
            const isBusy = busyIds.has(rec.id);

            return (
              <li className="recs-history-item" key={rec.id}>
                <Art rec={rec} />
                <div className="recs-history-body">
                  <div className="recs-history-top">
                    <span className="recs-history-person">
                      <strong>{person}</strong> · {formatShortDate(rec.created_at)}
                    </span>
                    <span className={`recs-status-badge recs-status-badge--${rec.status}`}>
                      {statusLabel(rec.status)}
                    </span>
                  </div>

                  <h2 className="recs-history-title">{rec.title}</h2>
                  <p className="recs-history-meta">{metaOf(rec)}</p>

                  {rec.note && (
                    <p className="recs-history-note">
                      {tabParam === "received" ? "Note: " : "Your note: "}
                      &ldquo;{rec.note}&rdquo;
                    </p>
                  )}

                  {tabParam === "received" ? (
                    <div className="recs-history-controls">
                      <div className="recs-history-actions">
                        <button
                          type="button"
                          className="friend-recs__btn friend-recs__btn--outline"
                          disabled={isBusy}
                          onClick={() => handlePlay(rec)}
                        >
                          {rec.item_type === "artist" ? "Open on Spotify" : "Play on Spotify"}
                        </button>
                        <button
                          type="button"
                          className={`friend-recs__btn friend-recs__btn--thumb ${
                            rec.rating === "up" ? "friend-recs__btn--thumb-up-active" : ""
                          }`}
                          aria-label={`Thumbs up: ${rec.title}`}
                          aria-pressed={rec.rating === "up"}
                          disabled={isBusy}
                          onClick={() => handleRate(rec, "up")}
                        >
                          <ThumbUpIcon />
                          <span>Thumbs up</span>
                        </button>
                        <button
                          type="button"
                          className={`friend-recs__btn friend-recs__btn--thumb ${
                            rec.rating === "down" ? "friend-recs__btn--thumb-down-active" : ""
                          }`}
                          aria-label={`Thumbs down: ${rec.title}`}
                          aria-pressed={rec.rating === "down"}
                          disabled={isBusy}
                          onClick={() => handleRate(rec, "down")}
                        >
                          <ThumbDownIcon />
                          <span>Thumbs down</span>
                        </button>
                        {!isEditing && (
                          <button
                            type="button"
                            className="friend-recs__btn friend-recs__btn--quiet"
                            disabled={isBusy}
                            onClick={() => startReply(rec)}
                          >
                            {rec.reply_note ? "Edit reply" : "Add reply"}
                          </button>
                        )}
                      </div>

                      {rec.reply_note && !isEditing && (
                        <p className="recs-history-reply">
                          Your reply: &ldquo;{rec.reply_note}&rdquo;
                        </p>
                      )}

                      {isEditing && (
                        <div className="recs-reply-editor">
                          <label htmlFor={`reply-input-${rec.id}`} className="sr-only">
                            Reply to {rec.sender_name || "friend"}
                          </label>
                          <input
                            id={`reply-input-${rec.id}`}
                            type="text"
                            maxLength={280}
                            className="recs-reply-input"
                            placeholder="Write a quick reply..."
                            value={replyDraft}
                            onChange={(e) => setReplyDraft(e.target.value)}
                          />
                          <div className="recs-reply-editor-actions">
                            <button
                              type="button"
                              className="friend-recs__btn friend-recs__btn--primary"
                              disabled={isBusy}
                              onClick={() => saveReply(rec)}
                            >
                              Save reply
                            </button>
                            <button
                              type="button"
                              className="friend-recs__btn friend-recs__btn--quiet"
                              disabled={isBusy}
                              onClick={() => {
                                setEditingReplyId(null);
                                setReplyDraft("");
                              }}
                            >
                              Cancel
                            </button>
                          </div>
                        </div>
                      )}
                    </div>
                  ) : (
                    <div className="recs-sent-feedback">
                      {rec.rating === "up" && (
                        <span className="recs-rating-pill recs-rating-pill--up">
                          <ThumbUpIcon /> Thumbs up
                        </span>
                      )}
                      {rec.rating === "down" && (
                        <span className="recs-rating-pill recs-rating-pill--down">
                          <ThumbDownIcon /> Thumbs down
                        </span>
                      )}
                      {!rec.rating && (
                        <span className="recs-rating-pill recs-rating-pill--pending">
                          Awaiting rating
                        </span>
                      )}
                      {rec.reply_note && (
                        <p className="recs-history-reply">
                          {rec.receiver_name || "Friend"} replied: &ldquo;{rec.reply_note}&rdquo;
                        </p>
                      )}
                    </div>
                  )}
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
