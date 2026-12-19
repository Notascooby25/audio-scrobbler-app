import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import AnalyticsPage from "../components/AnalyticsPage";
import {
  fetchFollowing,
  fetchFollowers,
  removeFollower,
  searchUsers,
  fetchLeaderboard,
  fetchFollowingCompatibility,
} from "../api";
import { readSession } from "../session";
import DateRangeSelector from "../components/DateRangeSelector";
import ModalDialog from "../components/ModalDialog";

export default function FollowingPage() {
  const session = readSession();
  const [activeTab, setActiveTab] = useState("following");
  const [following, setFollowing] = useState([]);
  const [followers, setFollowers] = useState([]);
  const [confirmingFollowerId, setConfirmingFollowerId] = useState(null);
  const [removingFollowerId, setRemovingFollowerId] = useState(null);
  const [removeError, setRemoveError] = useState("");
  const [discover, setDiscover] = useState([]);
  const [leaderboard, setLeaderboard] = useState([]);
  const [compatibilityMap, setCompatibilityMap] = useState({});
  const [selectedMatch, setSelectedMatch] = useState(null);
  const [status, setStatus] = useState(session?.accessToken ? "loading" : "idle");
  const [error, setError] = useState("");
  const [dateRange, setDateRange] = useState({
    range: "last.week",
    start_date: "",
    end_date: "",
    compare_to_previous: false,
  });

  useEffect(() => {
    if (!session?.accessToken) return;
    setStatus("loading");

    if (activeTab === "following") {
      Promise.all([
        fetchFollowing({ token: session.accessToken }),
        searchUsers({ token: session.accessToken, query: "" }),
        fetchFollowers({ token: session.accessToken }),
        fetchFollowingCompatibility({ token: session.accessToken }).catch(() => ({ results: [] })),
      ])
        .then(([followingData, discoverData, followersData, compatData]) => {
          setFollowing(followingData.results);
          setFollowers(followersData.results);
          const map = {};
          for (const item of compatData?.results || []) {
            map[item.user_id] = item;
          }
          setCompatibilityMap(map);
          const followingIds = new Set(followingData.results.map((u) => u.id));
          setDiscover(
            discoverData.results.filter((u) => !followingIds.has(u.id) && u.id !== session?.userId)
          );
          setStatus("ready");
        })
        .catch((requestError) => {
          setError(requestError.message);
          setStatus("error");
        });
    } else if (activeTab === "leaderboard") {
      fetchLeaderboard({ token: session.accessToken, dateRange })
        .then((data) => {
          setLeaderboard(data.results);
          setStatus("ready");
        })
        .catch((requestError) => {
          setError(requestError.message);
          setStatus("error");
        });
    }
  }, [activeTab, dateRange, session?.accessToken, session?.userId]);

  const renderUser = (user) => (
    <li key={user.id}>
      <span className="blocked-copy">
        <strong>{user.display_name}</strong>
        <small>@{user.username}</small>
        {user.last_scrobble && (
          <small style={{ marginTop: "0.25rem", color: "var(--color-text-muted)" }}>
            Last listened to: <em>{user.last_scrobble.track_name}</em> by{" "}
            {user.last_scrobble.artist_name}
          </small>
        )}
      </span>
      <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
        {compatibilityMap[user.id] && (
          <button
            type="button"
            className="settings-link"
            style={{ textTransform: "none" }}
            onClick={() => setSelectedMatch({ user, ...compatibilityMap[user.id] })}
          >
            {compatibilityMap[user.id].score}% match
          </button>
        )}
        <Link className="settings-link" to={`/profile/${user.id}`}>
          View profile
        </Link>
      </div>
    </li>
  );

  const handleRemoveFollower = async (follower) => {
    setRemovingFollowerId(follower.id);
    setRemoveError("");
    try {
      await removeFollower({ token: session.accessToken, userId: follower.id });
      setFollowers((current) => current.filter((item) => item.id !== follower.id));
      setConfirmingFollowerId(null);
    } catch (requestError) {
      setRemoveError(requestError.message);
    } finally {
      setRemovingFollowerId(null);
    }
  };

  const renderFollower = (follower) => (
    <li
      key={follower.id}
      className={confirmingFollowerId === follower.id ? "follower-confirming" : ""}
    >
      <span className="blocked-copy">
        <strong>{follower.display_name}</strong>
        <small>@{follower.username}</small>
        {confirmingFollowerId === follower.id && (
          <small className="follower-confirm-text" style={{ marginTop: "0.25rem" }}>
            Remove {follower.display_name}? They can follow you again.
          </small>
        )}
      </span>
      {confirmingFollowerId === follower.id ? (
        <span className="follower-actions">
          <button
            type="button"
            className="button-secondary"
            aria-label={`Confirm remove ${follower.username}`}
            disabled={removingFollowerId === follower.id}
            onClick={() => handleRemoveFollower(follower)}
          >
            Confirm
          </button>
          <button
            type="button"
            className="button-secondary"
            aria-label={`Cancel removing ${follower.username}`}
            disabled={removingFollowerId === follower.id}
            onClick={() => setConfirmingFollowerId(null)}
          >
            Cancel
          </button>
        </span>
      ) : (
        <button
          type="button"
          className="button-secondary"
          aria-label={`Remove ${follower.username}`}
          onClick={() => {
            setRemoveError("");
            setConfirmingFollowerId(follower.id);
          }}
        >
          Remove
        </button>
      )}
    </li>
  );

  return (
    <AnalyticsPage eyebrow="Community" title="Friends">
      <div
        className="library-segmented-group"
        style={{
          marginBottom: "16px",
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          flexWrap: "wrap",
          gap: "12px",
        }}
      >
        <div className="segmented-tabs" role="tablist" aria-label="Following tabs">
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "following"}
            className={`segmented-tab ${activeTab === "following" ? "active" : ""}`}
            onClick={() => setActiveTab("following")}
          >
            Following
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "leaderboard"}
            className={`segmented-tab ${activeTab === "leaderboard" ? "active" : ""}`}
            onClick={() => setActiveTab("leaderboard")}
          >
            Leaderboard
          </button>
        </div>
        <Link className="settings-link" to="/friend-recommendations">
          Recommendations
        </Link>
      </div>

      {!session?.accessToken && <p className="notice">Sign in to see who you follow.</p>}

      {session?.accessToken && activeTab === "leaderboard" && (
        <div style={{ marginBottom: "2rem" }}>
          <DateRangeSelector value={dateRange} onChange={setDateRange} showCompare={false} />
        </div>
      )}

      {status === "loading" && <p className="notice">Loading...</p>}
      {status === "error" && (
        <p className="notice notice-error" role="alert">
          {error}
        </p>
      )}

      {status === "ready" && activeTab === "following" && (
        <>
          {following.length === 0 ? (
            <p className="notice">You're not following anyone yet.</p>
          ) : (
            <ul className="blocked-list">{following.map(renderUser)}</ul>
          )}

          <div style={{ marginTop: "3rem" }}>
            <div className="section-heading">
              <h2 style={{ fontSize: "1.2rem", marginBottom: "1rem" }}>
                Followers ({followers.length})
              </h2>
            </div>
            {removeError && (
              <p className="notice notice-error" role="alert">
                {removeError}
              </p>
            )}
            {followers.length === 0 ? (
              <p className="notice">Nobody follows you yet.</p>
            ) : (
              <ul className="blocked-list">{followers.map(renderFollower)}</ul>
            )}
          </div>

          {discover.length > 0 && (
            <div style={{ marginTop: "3rem" }}>
              <div className="section-heading">
                <h2 style={{ fontSize: "1.2rem", marginBottom: "1rem" }}>Discover Users</h2>
              </div>
              <ul className="blocked-list">{discover.map(renderUser)}</ul>
            </div>
          )}
        </>
      )}

      {status === "ready" && activeTab === "leaderboard" && (
        <>
          {leaderboard.length === 0 ? (
            <p className="notice">No listening data for this period.</p>
          ) : (
            <ul className="blocked-list">
              {leaderboard.map((item, index) => (
                <li key={item.user.id}>
                  <div style={{ display: "flex", alignItems: "center", gap: "1rem" }}>
                    <div
                      style={{
                        width: "24px",
                        textAlign: "center",
                        fontWeight: "600",
                        color: "var(--color-text-muted)",
                      }}
                    >
                      {index + 1}
                    </div>
                    <span className="blocked-copy">
                      <strong>
                        {item.user.display_name} {item.user.id === session?.userId ? "(You)" : ""}
                      </strong>
                      <small>@{item.user.username}</small>
                      <small style={{ marginTop: "0.25rem", color: "var(--color-text-muted)" }}>
                        {item.scrobble_count.toLocaleString()} scrobbles •{" "}
                        {item.unique_artists.toLocaleString()} artists
                      </small>
                    </span>
                  </div>
                  <Link className="settings-link" to={`/profile/${item.user.id}`}>
                    View profile
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </>
      )}
      {selectedMatch && (
        <ModalDialog
          isOpen
          onClose={() => setSelectedMatch(null)}
          ariaLabelledBy="taste-match-modal-title"
          dialogClassName="modal-dialog sfm-modal"
        >
          <div className="sfm-modal-head">
            <div>
              <h3 id="taste-match-modal-title">
                {selectedMatch.user.display_name} · {selectedMatch.score}% taste match
              </h3>
              <p>Based on your top 50 artists over the last 90 days.</p>
            </div>
            <button
              type="button"
              className="sfm-close"
              onClick={() => setSelectedMatch(null)}
              aria-label="Close"
            >
              &times;
            </button>
          </div>
          <div style={{ display: "grid", gap: "1rem", marginTop: "0.75rem" }}>
            <div>
              <strong>Artists you both love</strong>
              {selectedMatch.shared_artists?.length ? (
                <p style={{ margin: "0.25rem 0 0", color: "var(--color-text-muted)" }}>
                  {selectedMatch.shared_artists.join(", ")}
                </p>
              ) : (
                <p style={{ margin: "0.25rem 0 0", color: "var(--color-text-muted)" }}>
                  No shared top artists in the last 90 days.
                </p>
              )}
            </div>
            <div>
              <strong>Try next from their rotation</strong>
              {selectedMatch.try_next?.length ? (
                <p style={{ margin: "0.25rem 0 0", color: "var(--color-text-muted)" }}>
                  {selectedMatch.try_next.join(", ")}
                </p>
              ) : (
                <p style={{ margin: "0.25rem 0 0", color: "var(--color-text-muted)" }}>
                  You already listen to their top artists!
                </p>
              )}
            </div>
          </div>
        </ModalDialog>
      )}
    </AnalyticsPage>
  );
}
