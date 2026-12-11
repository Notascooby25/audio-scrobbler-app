import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  fetchSpotifyStatus,
  fetchUserProfile,
  fetchNowPlaying,
  followUser,
  redirectToAuthorization,
  requestSpotifyAuthorization,
  unfollowUser,
} from "../api";
import FollowButton from "../components/FollowButton";
import Artwork from "../components/Artwork";
import CopyScrobblesModal from "../components/profile/CopyScrobblesModal";
import ShareScrobblesModal from "../components/profile/ShareScrobblesModal";
import { formatScrobbleTime } from "../timeFormatting";
import { clearSession } from "../session";

function readSavedSession() {
  try {
    return JSON.parse(localStorage.getItem("audio-scrobbler-session") || "null");
  } catch {
    return null;
  }
}

export default function ProfilePage() {
  const { userId: routeUserId } = useParams();
  const savedSession = readSavedSession();
  const token = savedSession?.accessToken;
  const targetUserId = routeUserId ? Number(routeUserId) : savedSession?.userId;

  const [profile, setProfile] = useState(null);
  const [nowPlaying, setNowPlaying] = useState(null);
  const [status, setStatus] = useState("idle");
  const [error, setError] = useState("");
  const [connectError, setConnectError] = useState("");
  const [spotifyRetryAfter, setSpotifyRetryAfter] = useState(null);
  const [showCopyModal, setShowCopyModal] = useState(false);
  const [showShareModal, setShowShareModal] = useState(false);
  const navigate = useNavigate();

  const handleSignOut = () => {
    clearSession();
    navigate("/", { replace: true });
    if (typeof window !== "undefined" && window.location) {
      window.location.reload();
    }
  };

  useEffect(() => {
    fetchSpotifyStatus()
      .then((result) => setSpotifyRetryAfter(result.rate_limited ? result.retry_after : null))
      .catch(() => {});
  }, []);

  const loadProfile = async () => {
    if (!token || !targetUserId) {
      setStatus("idle");
      return;
    }
    setStatus("loading");
    setError("");
    try {
      const data = await fetchUserProfile({ token, userId: targetUserId });
      setProfile(data);
      try {
        const npData = await fetchNowPlaying({ token, userId: targetUserId });
        setNowPlaying(npData);
      } catch (npError) {
        // Ignore now playing errors silently
        console.error("Failed to load now playing", npError);
      }
      setStatus("ready");
    } catch (requestError) {
      setError(requestError.message);
      setStatus("error");
    }
  };

  // Poll now playing every 10 seconds
  useEffect(() => {
    if (!token || !targetUserId || status !== "ready") return;
    const interval = setInterval(async () => {
      try {
        const npData = await fetchNowPlaying({ token, userId: targetUserId });
        setNowPlaying(npData);
      } catch (npError) {
        // ignore
      }
    }, 10000);
    return () => clearInterval(interval);
  }, [token, targetUserId, status]);

  useEffect(() => {
    loadProfile();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token, targetUserId]);

  const connectSpotify = async (forceDialog = false) => {
    setConnectError("");
    try {
      const { authorization_url: authorizationUrl } =
        await requestSpotifyAuthorization(forceDialog);
      redirectToAuthorization(authorizationUrl);
    } catch (requestError) {
      setConnectError(requestError.message);
    }
  };

  const toggleFollow = async () => {
    if (!profile) return;
    setStatus("loading");
    try {
      const action = profile.is_following ? unfollowUser : followUser;
      const result = await action({ token, userId: targetUserId });
      setProfile({
        ...profile,
        is_following: result.following,
        follower_count: result.follower_count,
      });
      setStatus("ready");
    } catch (requestError) {
      setError(requestError.message);
      setStatus("error");
    }
  };

  return (
    <section className="dashboard" aria-labelledby="profile-heading">
      <div className="section-heading">
        <div>
          <p className="section-kicker">Profile</p>
          <h1 id="profile-heading">Profile</h1>
        </div>
      </div>

      {!token && (
        <div className="profile-connect">
          <p className="notice">
            <span className="connect-source-status disconnected" style={{ marginRight: "0.5rem" }}>
              Not connected
            </span>
            Connect Spotify from the <Link to="/connect">Connect page</Link> to create your profile.
          </p>
          <button
            type="button"
            onClick={() => connectSpotify(false)}
            disabled={Boolean(spotifyRetryAfter)}
          >
            Connect Spotify
          </button>
          {spotifyRetryAfter && (
            <p className="notice">
              Spotify is rate-limiting this app. Try again after{" "}
              {new Date(spotifyRetryAfter).toLocaleTimeString()}.
            </p>
          )}
          {connectError && (
            <p className="notice notice-error" role="alert">
              {connectError}
            </p>
          )}
        </div>
      )}

      {token && !targetUserId && (
        <p className="notice">
          Connect Spotify from the <Link to="/connect">Connect page</Link> to view your profile.
        </p>
      )}

      {token && targetUserId && status === "loading" && (
        <p className="notice">Loading profile...</p>
      )}
      {token && targetUserId && status === "error" && (
        <p className="notice notice-error" role="alert">
          {error}
        </p>
      )}

      {token && targetUserId && profile && (
        <div className="profile-card">
          <div className="profile-header">
            <h2 className="profile-username">@{profile.username}</h2>
            <p className="profile-display-name">{profile.display_name}</p>
          </div>

          <dl className="profile-stats">
            <div>
              <dt>Followers</dt>
              <dd>{profile.follower_count}</dd>
            </div>
            <div>
              <dt>Following</dt>
              <dd>{profile.following_count}</dd>
            </div>
          </dl>

          {!profile.is_self && (
            <FollowButton
              isFollowing={profile.is_following}
              onToggle={toggleFollow}
              disabled={status === "loading"}
            />
          )}

          {profile.is_self && (
            <div className="profile-button-row">
              <span className="connect-source-status connected">Connected to Spotify</span>
              <Link className="profile-settings-button" to="/settings">
                Settings
              </Link>
              <Link className="profile-settings-button" to="/connect">
                Connect
              </Link>
              <Link className="profile-settings-button" to="/following">
                Following
              </Link>
              <button
                type="button"
                className="profile-settings-button profile-signout-button"
                onClick={handleSignOut}
              >
                Sign out
              </button>
            </div>
          )}

          {nowPlaying && nowPlaying.is_playing && (
            <div className="profile-track-card now-playing">
              <div className="profile-track-card-header">
                <span className="profile-live-indicator">
                  <span className="profile-live-dot" aria-hidden="true" />
                  Now Playing
                </span>
              </div>
              <div className="profile-track-card-content">
                <div className="profile-track-artwork-wrap">
                  <Artwork
                    className="profile-track-artwork"
                    src={nowPlaying.artwork_url}
                    label={nowPlaying.track_name}
                  />
                </div>
                <div className="profile-track-details">
                  <h3 className="profile-track-title">{nowPlaying.track_name}</h3>
                  <p className="profile-track-artist">{nowPlaying.artist_name}</p>
                  {nowPlaying.album_name && (
                    <p className="profile-track-album">{nowPlaying.album_name}</p>
                  )}
                </div>
              </div>
            </div>
          )}

          {profile.can_view_details && profile.last_scrobble && (
            <div className="profile-track-card last-scrobbled">
              <div className="profile-track-card-header">
                <span className="profile-card-kicker">Last Scrobbled</span>
                <time className="profile-card-time" dateTime={profile.last_scrobble.played_at}>
                  {formatScrobbleTime(profile.last_scrobble.played_at, Date.now(), "absolute")}
                </time>
              </div>
              <div className="profile-track-card-content">
                <div className="profile-track-artwork-wrap">
                  <Artwork
                    className="profile-track-artwork"
                    src={profile.last_scrobble.artwork_url}
                    label={profile.last_scrobble.track_name}
                  />
                </div>
                <div className="profile-track-details">
                  <h3 className="profile-track-title">{profile.last_scrobble.track_name}</h3>
                  <p className="profile-track-artist">{profile.last_scrobble.artist_name}</p>
                  {profile.last_scrobble.album_name && (
                    <p className="profile-track-album">{profile.last_scrobble.album_name}</p>
                  )}
                </div>
              </div>
            </div>
          )}

          {profile.can_view_details && (
            <nav className="profile-actions" aria-label={`${profile.username}'s listening history`}>
              <Link to={profile.is_self ? "/library" : `/library?userId=${profile.id}`}>
                View Library
              </Link>
              <Link to={profile.is_self ? "/gigs" : `/gigs?userId=${profile.id}`}>View Gigs</Link>
              <Link
                to={
                  profile.is_self
                    ? "/reports?range=last.week"
                    : `/reports?userId=${profile.id}&range=last.week`
                }
              >
                View Last 7 Days
              </Link>
              <Link
                to={
                  profile.is_self
                    ? "/reports?range=last.month"
                    : `/reports?userId=${profile.id}&range=last.month`
                }
              >
                View Last Month
              </Link>
              <Link
                to={
                  profile.is_self
                    ? "/reports?range=last.year"
                    : `/reports?userId=${profile.id}&range=last.year`
                }
              >
                View Last Year
              </Link>
              <Link
                to={
                  profile.is_self
                    ? "/reports?range=all.time"
                    : `/reports?userId=${profile.id}&range=all.time`
                }
              >
                View All Time
              </Link>
              {!profile.is_self && (
                <button type="button" onClick={() => setShowCopyModal(true)}>
                  Copy Scrobbles
                </button>
              )}
              {!profile.is_self && (
                <button type="button" onClick={() => setShowShareModal(true)}>
                  Share Scrobbles
                </button>
              )}
            </nav>
          )}

          {!profile.can_view_details && (
            <p className="notice">Follow this user to see their last scrobbled track.</p>
          )}
        </div>
      )}

      {showCopyModal && profile && (
        <CopyScrobblesModal
          userId={profile.id}
          username={profile.username}
          onClose={() => setShowCopyModal(false)}
        />
      )}

      {showShareModal && profile && (
        <ShareScrobblesModal
          userId={profile.id}
          username={profile.username}
          onClose={() => setShowShareModal(false)}
        />
      )}
    </section>
  );
}
