import React, { useState, useEffect, useRef } from "react";
import { createPortal } from "react-dom";
import { fetchFollowing, sendRecommendation } from "../../api";
import { useDialogAccessibility } from "../ModalDialog";

export default function RecommendModal({ token, item, onClose }) {
  const [following, setFollowing] = useState([]);
  const [loading, setLoading] = useState(true);
  const [selectedUserId, setSelectedUserId] = useState(null);
  const [note, setNote] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState(null);
  const dialogRef = useRef(null);
  const [sent, setSent] = useState(false);
  useDialogAccessibility(dialogRef, { isOpen: true, onClose, disabled: submitting });

  useEffect(() => {
    if (!sent) return;
    const timer = window.setTimeout(() => {
      onClose();
    }, 1200);
    return () => window.clearTimeout(timer);
  }, [sent, onClose]);

  useEffect(() => {
    let active = true;
    fetchFollowing({ token })
      .then((res) => {
        if (!active) return;
        setFollowing(res.results || []);
        setLoading(false);
      })
      .catch((err) => {
        if (!active) return;
        setError(err.message || "Failed to load following list");
        setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [token]);

  const itemTitle = String(item?.title || "").trim();

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!selectedUserId) {
      setError("Please select a friend first");
      return;
    }
    if (!itemTitle) {
      setError("Cannot send a recommendation without a title");
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      const itemType = item.itemType || "track";
      const trackId =
        itemType === "track" && item.spotifyTrackId ? String(item.spotifyTrackId).trim() : "";
      const spotifyUri = item.spotifyUri || (trackId ? `spotify:track:${trackId}` : null);
      const spotifyUrl =
        item.spotifyUrl || (trackId ? `https://open.spotify.com/track/${trackId}` : null);
      await sendRecommendation({
        token,
        payload: {
          receiver_id: Number(selectedUserId),
          item_type: itemType,
          title: itemTitle.slice(0, 255),
          artist_name: String(item.artist || itemTitle)
            .trim()
            .slice(0, 255),
          album_name: item.album ? String(item.album).trim().slice(0, 255) : null,
          image_url: item.imageUrl || null,
          spotify_uri: spotifyUri,
          spotify_url: spotifyUrl,
          note: note.trim() ? note.trim().slice(0, 280) : null,
        },
      });
      setSubmitting(false);
      setSent(true);
    } catch (err) {
      setError(err.message || "Failed to send recommendation");
      setSubmitting(false);
    }
  };

  const modalContent = (
    <div
      className="modal-backdrop"
      style={{ zIndex: 10000 }}
      onClick={(e) => {
        if (e.target === e.currentTarget && !submitting) onClose();
      }}
    >
      <div
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby="recommend-modal-title"
        tabIndex={-1}
        className="modal-dialog"
        style={{ maxWidth: "460px" }}
      >
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            marginBottom: "16px",
          }}
        >
          <h2
            id="recommend-modal-title"
            style={{ margin: 0, fontSize: "1.15rem", color: "var(--color-ink)" }}
          >
            Recommend to a Friend
          </h2>
          <button
            type="button"
            onClick={onClose}
            style={{
              background: "none",
              border: "none",
              color: "var(--color-muted)",
              fontSize: "1.4rem",
              cursor: "pointer",
              padding: "4px 8px",
              lineHeight: 1,
              textTransform: "none",
            }}
            aria-label="Close"
          >
            &times;
          </button>
        </div>

        <div style={{ fontSize: "0.9rem", color: "var(--color-muted)", marginBottom: "14px" }}>
          Sharing <strong>{item.title}</strong>
          {item.artist && item.artist !== item.title ? ` by ${item.artist}` : ""}
        </div>

        {sent ? (
          <p className="notice" role="status" style={{ textAlign: "center", fontWeight: 600 }}>
            Message sent!
          </p>
        ) : null}

        {error && (
          <div
            role="alert"
            style={{
              color: "var(--color-danger, #d32f2f)",
              background: "var(--color-danger-soft, #fde8e8)",
              padding: "8px 12px",
              borderRadius: "4px",
              fontSize: "0.85rem",
              marginBottom: "12px",
            }}
          >
            {error}
          </div>
        )}

        {loading ? (
          <p style={{ color: "var(--color-muted)", fontSize: "0.9rem" }}>
            Loading followed users...
          </p>
        ) : following.length === 0 ? (
          <p style={{ color: "var(--color-muted)", fontSize: "0.9rem" }}>
            You aren&apos;t following anyone yet. Visit Profiles to find and follow friends first!
          </p>
        ) : (
          <form onSubmit={handleSubmit}>
            <label
              id="recommend-choose-friend-label"
              style={{
                display: "block",
                fontSize: "0.85rem",
                fontWeight: 600,
                color: "var(--color-ink)",
                marginBottom: "6px",
              }}
            >
              Choose a friend:
            </label>
            <div
              role="radiogroup"
              aria-labelledby="recommend-choose-friend-label"
              style={{
                maxHeight: "150px",
                overflowY: "auto",
                border: "1px solid var(--color-border)",
                borderRadius: "6px",
                marginBottom: "14px",
                background: "var(--color-canvas)",
              }}
            >
              {following.map((u) => {
                const isSelected = selectedUserId === u.id;
                return (
                  <button
                    key={u.id}
                    type="button"
                    role="radio"
                    aria-checked={isSelected}
                    onClick={() => {
                      setSelectedUserId(u.id);
                      if (error) setError(null);
                    }}
                    style={{
                      width: "100%",
                      textAlign: "left",
                      border: "none",
                      borderBottom: "1px solid var(--color-border-subtle, #eee)",
                      padding: "10px 12px",
                      cursor: "pointer",
                      background: isSelected
                        ? "var(--color-accent-soft, rgba(0, 102, 255, 0.1))"
                        : "transparent",
                      color: "var(--color-ink)",
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "center",
                      textTransform: "none",
                      fontFamily: "inherit",
                      fontSize: "inherit",
                    }}
                  >
                    <span style={{ fontWeight: isSelected ? 600 : 400, color: "var(--color-ink)" }}>
                      {u.display_name || u.username}
                    </span>
                    {isSelected && (
                      <span
                        aria-hidden="true"
                        style={{ color: "var(--color-primary)", fontWeight: 700 }}
                      >
                        ✓
                      </span>
                    )}
                  </button>
                );
              })}
            </div>

            <label
              htmlFor="recommend-note"
              style={{
                display: "block",
                fontSize: "0.85rem",
                fontWeight: 600,
                color: "var(--color-ink)",
                marginBottom: "6px",
              }}
            >
              Add a note (optional):
            </label>
            <textarea
              id="recommend-note"
              value={note}
              onChange={(e) => setNote(e.target.value)}
              placeholder="Add a note for your friend..."
              maxLength={280}
              rows={3}
              style={{
                width: "100%",
                boxSizing: "border-box",
                padding: "8px",
                borderRadius: "6px",
                background: "var(--color-canvas)",
                color: "var(--color-ink)",
                border: "1px solid var(--color-border)",
                marginBottom: "12px",
                resize: "vertical",
                fontSize: "0.9rem",
                fontFamily: "inherit",
              }}
            />

            {!selectedUserId && (
              <p
                style={{
                  fontSize: "0.82rem",
                  color: "var(--color-muted)",
                  margin: "0 0 12px",
                }}
              >
                Select a friend above to send.
              </p>
            )}

            <div className="modal-actions" style={{ marginTop: 0 }}>
              <button type="button" onClick={onClose} className="modal-cancel-button">
                Cancel
              </button>
              <button
                type="submit"
                disabled={!selectedUserId || submitting || !itemTitle}
                className="button button-primary"
                style={{ textTransform: "none" }}
              >
                {submitting ? "Sending..." : "Send Recommendation"}
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  );

  return typeof document !== "undefined" ? createPortal(modalContent, document.body) : modalContent;
}
