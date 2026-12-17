import { Fragment, useEffect, useRef, useState } from "react";
import { Link, Navigate, useSearchParams } from "react-router-dom";
import AnalyticsPage from "../components/AnalyticsPage";
import {
  enableLikedTracksSync,
  fetchBlocks,
  fetchScrobbleSettings,
  fetchUserSettings,
  removeBlock,
  updateScrobbleSettings,
  updateUserSettings,
  startArtworkBackfill,
  fetchImportBatches,
  advancedDeleteImports,
  downloadScrobblesExport,
  requestSpotifyAuthorization,
  redirectToAuthorization,
  fetchNotifications,
  markNotificationsRead,
  deleteNotification,
  clearNotifications,
  generateJukeboxShortcutToken,
  revokeJukeboxShortcutToken,
  API_BASE_URL,
} from "../api";
import { readSession } from "../session";
import ImportProgressBar from "../components/ImportProgressBar";
import HistoryImportPanel from "../components/HistoryImportPanel";
import ConfirmDeleteModal from "../components/ConfirmDeleteModal";
import ScopeCreepTools from "../components/ScopeCreepTools";
import YouTubeScrobblerTools from "../components/YouTubeScrobblerTools";
import LiveRadioTools from "../components/LiveRadioTools";
import UserGuideSection from "../components/settings/UserGuideSection";
import FaqSection from "../components/settings/FaqSection";
import DevicePushSection from "../components/settings/DevicePushSection";
import HomeCitySection from "../components/settings/HomeCitySection";
import BlockedItemsSection from "../components/settings/BlockedItemsSection";
import { useSkin } from "../skins/useSkin";
import { DEFAULT_SKIN_ID, getAvailableSkins } from "../skins";

const SETTINGS_TABS = [
  ["general", "General"],
  ["views", "Views"],
  ["scrobble", "Scrobble"],
  ["data", "Data"],
  ["notifications", "Notifications"],
  ["guide", "User Guide"],
  ["faq", "FAQ"],
  ["danger", "Danger Zone"],
];

// A batch is one source in one import hour. Two sources can share an hour, so
// the dropdown value must include the source or the second one can't be picked.
const batchKey = (batch) => `${batch.source}|${batch.batch_time}`;

const POLL_INTERVAL_OPTIONS = [5, 10, 15, 30, 60];
const PAGE_SIZE_OPTIONS = [5, 10, 20, 50, 100, 250];

const CATEGORY_VIEW_OPTIONS = [
  {
    key: "scrobbles",
    name: "Scrobbles",
    viewKey: "scrobbles_view",
    sizeKey: "scrobbles_page_size",
  },
  { key: "artists", name: "Artists", viewKey: "artists_view", sizeKey: "artists_page_size" },
  { key: "albums", name: "Albums", viewKey: "albums_view", sizeKey: "albums_page_size" },
  { key: "tracks", name: "Tracks", viewKey: "tracks_view", sizeKey: "tracks_page_size" },
];

const ACCENT_PRESETS = [
  { id: "blue_monday", name: "Blue Monday", artist: "New Order", hex: "#0066FF" },
  { id: "spotify_green", name: "Green Eyes", artist: "Coldplay", hex: "#117A37" },
  { id: "red_red_wine", name: "Red Red Wine", artist: "UB40", hex: "#D11640" },
  { id: "purple_rain", name: "Purple Rain", artist: "Prince", hex: "#7C3AED" },
  { id: "fools_gold", name: "Fool's Gold", artist: "The Stone Roses", hex: "#B45309" },
  { id: "paint_it_black", name: "Paint It Black", artist: "The Rolling Stones", hex: "#475569" },
  { id: "pretty_in_pink", name: "Pretty in Pink", artist: "The Psychedelic Furs", hex: "#BE185D" },
  { id: "orange_crush", name: "Orange Crush", artist: "R.E.M.", hex: "#C2410C" },
];
export default function SettingsPage() {
  const session = readSession();
  const { id: activeSkinId, skin: currentSkin, setSkin } = useSkin();
  const [searchParams, setSearchParams] = useSearchParams();
  const tabParam = searchParams.get("tab");

  const [activeTab, setActiveTab] = useState(() => {
    if (tabParam === "scopecreep") return "scrobble";
    if (
      ["general", "views", "scrobble", "data", "notifications", "guide", "faq", "danger"].includes(
        tabParam
      )
    ) {
      return tabParam;
    }
    return "general";
  });
  const [scrobbleToolMode, setScrobbleToolMode] = useState(() => {
    if (tabParam === "youtube") return "youtube";
    return "bbc";
  });
  const [settings, setSettings] = useState(null);
  const [status, setStatus] = useState("idle");
  const [scrobbleSettings, setScrobbleSettings] = useState(null);
  const [scrobbleStatus, setScrobbleStatus] = useState("idle");
  const [likedSyncStatus, setLikedSyncStatus] = useState("idle");
  const [blocks, setBlocks] = useState([]);
  const [blocksError, setBlocksError] = useState("");
  const [deleteMode, setDeleteMode] = useState("source");
  const [deleteSource, setDeleteSource] = useState("youtube");
  const [deleteStartDate, setDeleteStartDate] = useState("");
  const [deleteEndDate, setDeleteEndDate] = useState("");
  const [deleteBatch, setDeleteBatch] = useState("");
  const [importBatches, setImportBatches] = useState([]);
  const [advancedDeleteState, setAdvancedDeleteState] = useState("idle");
  const [advancedDeleteError, setAdvancedDeleteError] = useState("");
  const [backfillState, setBackfillState] = useState("idle");
  const [backfillProgress, setBackfillProgress] = useState(null);
  const [exportingFormat, setExportingFormat] = useState(null);
  const [exportError, setExportError] = useState("");
  const [shortcutToken, setShortcutToken] = useState("");
  const [shortcutBusy, setShortcutBusy] = useState(false);
  const [shortcutError, setShortcutError] = useState("");
  const [shortcutCopied, setShortcutCopied] = useState("");
  const [notifications, setNotifications] = useState([]);
  const [notificationsLoading, setNotificationsLoading] = useState(false);
  const saveTimer = useRef(null);

  const handleExport = async (format) => {
    if (!session?.accessToken) return;
    setExportingFormat(format);
    setExportError("");
    try {
      await downloadScrobblesExport({ token: session.accessToken, format });
    } catch (err) {
      setExportError(err.message || "Failed to download export");
    } finally {
      setExportingFormat(null);
    }
  };

  useEffect(() => {
    if (activeTab === "notifications" && session?.accessToken) {
      setNotificationsLoading(true);
      fetchNotifications({ token: session.accessToken })
        .then((data) => {
          setNotifications(data);
          setNotificationsLoading(false);
          // Mark them as read if there are unread ones
          if (data.some((n) => !n.is_read)) {
            markNotificationsRead({ token: session.accessToken }).then(() => {
              window.dispatchEvent(new Event("notifications_read"));
            });
          }
        })
        .catch((e) => {
          console.error(e);
          setNotificationsLoading(false);
        });
    }
  }, [activeTab, session?.accessToken]);

  useEffect(() => {
    if (!session?.accessToken || tabParam === "changelog") return;
    setStatus("loading");
    fetchUserSettings({ token: session.accessToken })
      .then((data) => {
        setSettings(data);
        if (data.match_album_sleeve !== undefined) {
          localStorage.setItem("audio-scrobbler-match-sleeve", String(data.match_album_sleeve));
        }
        setStatus("ready");
      })
      .catch(() => setStatus("error"));
    fetchBlocks({ token: session.accessToken })
      .then((data) => setBlocks(data.blocks))
      .catch(() => setBlocksError("Blocked items could not be loaded."));
    fetchScrobbleSettings({ token: session.accessToken })
      .then(setScrobbleSettings)
      .catch(() => {});
  }, []);

  useEffect(() => () => clearTimeout(saveTimer.current), []);

  const changeSetting = (key, value) => {
    const next = { ...settings, [key]: value };
    setSettings(next);
    setStatus("saving");

    if (key === "theme") {
      localStorage.setItem("audio-scrobbler-theme", value);
      document.documentElement.setAttribute("data-theme", value);
    }

    if (key === "skin") {
      setSkin(value);
    }

    if (key === "match_album_sleeve") {
      localStorage.setItem("audio-scrobbler-match-sleeve", String(value));
      window.dispatchEvent(new Event("audio-scrobbler-match-sleeve-changed"));
    }

    if (key === "accent_color") {
      localStorage.setItem("audio-scrobbler-accent", value);
      document.documentElement.setAttribute("data-accent", value);
    }

    clearTimeout(saveTimer.current);
    saveTimer.current = setTimeout(() => {
      updateUserSettings({ token: session.accessToken, changes: { [key]: value } })
        .then((saved) => {
          setSettings(saved);
          setStatus("saved");
        })
        .catch(() => setStatus("error"));
    }, 350);
  };

  const scrobbleSaveTimer = useRef(null);
  const pendingScrobbleChanges = useRef({});
  useEffect(() => () => clearTimeout(scrobbleSaveTimer.current), []);

  const changeScrobbleSetting = (key, value) => {
    const next = { ...scrobbleSettings, [key]: value };
    setScrobbleSettings(next);
    setScrobbleStatus("saving");
    pendingScrobbleChanges.current = { ...pendingScrobbleChanges.current, [key]: value };
    clearTimeout(scrobbleSaveTimer.current);
    scrobbleSaveTimer.current = setTimeout(() => {
      const changes = pendingScrobbleChanges.current;
      pendingScrobbleChanges.current = {};
      updateScrobbleSettings({ token: session.accessToken, changes })
        .then((saved) => {
          setScrobbleSettings(saved);
          setScrobbleStatus("saved");
        })
        .catch(() => setScrobbleStatus("error"));
    }, 350);
  };

  const [reconnectingSpotify, setReconnectingSpotify] = useState(false);
  const [reconnectError, setReconnectError] = useState("");

  const reconnectSpotify = async () => {
    setReconnectingSpotify(true);
    setReconnectError("");
    try {
      sessionStorage.setItem("spotify_auth_return_to", "/settings?tab=scrobble");
      const { authorization_url: authUrl } = await requestSpotifyAuthorization(true);
      redirectToAuthorization(authUrl);
    } catch (err) {
      setReconnectError(err.message || "Failed to start Spotify authorisation");
      setReconnectingSpotify(false);
    }
  };

  const triggerLikedTracksSync = async () => {
    setLikedSyncStatus("saving");
    try {
      const saved = await enableLikedTracksSync({ token: session.accessToken });
      setScrobbleSettings(saved);
      setLikedSyncStatus("saved");
    } catch {
      setLikedSyncStatus("error");
    }
  };

  const unblock = async (blockIds) => {
    setBlocksError("");
    const ids = Array.isArray(blockIds) ? blockIds : [blockIds];
    try {
      await Promise.all(ids.map((id) => removeBlock({ token: session.accessToken, blockId: id })));
      setBlocks((current) => current.filter((block) => !ids.includes(block.id)));
    } catch {
      setBlocksError("Unblock failed. Try again.");
    }
  };

  const [confirmModalOpen, setConfirmModalOpen] = useState(false);
  const [deletePendingParams, setDeletePendingParams] = useState(null);
  const [deletePendingDesc, setDeletePendingDesc] = useState("");

  useEffect(() => {
    if (!session?.accessToken || tabParam === "changelog") return;
    fetchImportBatches({ token: session.accessToken })
      .then((res) => setImportBatches(res.batches || []))
      .catch((err) => console.error("Could not fetch batches", err));
  }, [session?.accessToken]);

  const promptAdvancedDelete = () => {
    setAdvancedDeleteError("");

    let source = null,
      startDate = null,
      endDate = null,
      batchTime = null;
    let desc = "";

    if (deleteMode === "source") {
      source = deleteSource;
      desc = `You are about to permanently delete all ${deleteSource.toUpperCase()} scrobbles from your library.`;
    } else if (deleteMode === "date") {
      startDate = deleteStartDate ? new Date(deleteStartDate).toISOString() : null;
      endDate = deleteEndDate ? new Date(deleteEndDate).toISOString() : null;
      if (!startDate && !endDate) {
        setAdvancedDeleteError("Please specify at least one date.");
        return;
      }
      desc = `You are about to permanently delete all scrobbles between ${deleteStartDate || "the beginning"} and ${deleteEndDate || "today"}.`;
    } else if (deleteMode === "batch") {
      const matchedBatch = importBatches.find((b) => batchKey(b) === deleteBatch);
      if (!matchedBatch) {
        setAdvancedDeleteError("Please select a batch.");
        return;
      }
      // A batch is one source in one import hour, so send both to the server.
      // Without the source, a batch delete would also remove every other
      // source imported in the same hour.
      source = matchedBatch.source;
      batchTime = matchedBatch.batch_time;
      desc = `You are about to permanently delete ${matchedBatch.source} scrobbles from the import batch on ${new Date(batchTime).toLocaleString()} (${matchedBatch.count} scrobbles).`;
    }

    setDeletePendingParams({ source, startDate, endDate, batchTime });
    setDeletePendingDesc(desc);
    setConfirmModalOpen(true);
  };

  const executeConfirmedDelete = async () => {
    if (!deletePendingParams) return;
    setAdvancedDeleteState("deleting");
    setAdvancedDeleteError("");

    try {
      const result = await advancedDeleteImports({
        token: session.accessToken,
        ...deletePendingParams,
      });
      setAdvancedDeleteState(`deleted:${result.deleted}`);
      setConfirmModalOpen(false);
      setDeletePendingParams(null);

      // Refresh batches
      fetchImportBatches({ token: session.accessToken })
        .then((res) => setImportBatches(res.batches || []))
        .catch((err) => console.error(err));
    } catch (err) {
      setAdvancedDeleteError(err.message || "Failed to delete scrobbles.");
      setAdvancedDeleteState("error");
      setConfirmModalOpen(false);
    }
  };

  const abortBackfillRef = useRef(null);

  const triggerArtworkBackfill = async () => {
    setBackfillState("running");
    setBackfillProgress(null);
    abortBackfillRef.current = new AbortController();

    try {
      const result = await startArtworkBackfill({
        token: session.accessToken,
        onProgress: (progress) => setBackfillProgress(progress),
        signal: abortBackfillRef.current.signal,
      });
      setBackfillState("complete");
      setBackfillProgress(result);
    } catch (err) {
      if (err.name === "AbortError") {
        setBackfillState("idle");
        setBackfillProgress(null);
      } else {
        setBackfillState("error");
      }
    }
  };

  const cancelBackfill = () => {
    if (abortBackfillRef.current) {
      abortBackfillRef.current.abort();
    }
  };

  if (tabParam === "changelog") {
    return <Navigate to="/changelog" replace />;
  }

  return (
    <AnalyticsPage eyebrow="Preferences" title="Settings">
      {!session?.accessToken && (
        <p className="notice">Connect Spotify to manage your personal settings.</p>
      )}
      {status === "loading" && <p className="notice">Loading settings...</p>}
      {status === "error" && (
        <p className="notice notice-error" role="alert">
          Settings could not be loaded or saved.
        </p>
      )}
      {session?.accessToken && (
        <div className="library-tabs settings-tabs" role="tablist" aria-label="Settings sections">
          {SETTINGS_TABS.map(([value, label]) => (
            <button
              key={value}
              type="button"
              role="tab"
              id={`settings-tab-${value}`}
              aria-controls={`settings-panel-${value}`}
              aria-selected={activeTab === value}
              className={`settings-tab${activeTab === value ? " active" : ""}${value === "danger" ? " destructive" : ""}`}
              onClick={() => {
                setActiveTab(value);
                setSearchParams((prev) => {
                  const next = new URLSearchParams(prev);
                  next.set("tab", value);
                  return next;
                });
              }}
            >
              {label}
            </button>
          ))}
        </div>
      )}
      {activeTab === "general" && settings && (
        <>
          <div
            className="settings-form"
            role="tabpanel"
            id="settings-panel-general"
            aria-labelledby="settings-tab-general"
          >
            {(() => {
              const isSkinPreviewActive =
                Boolean(searchParams.get("skin")) || activeSkinId !== "classic";
              const availableSkins = getAvailableSkins({ includeHidden: isSkinPreviewActive });
              if (availableSkins.length <= 1) return null;
              return (
                <label>
                  Skin
                  <select
                    aria-label="Skin"
                    value={settings.skin || activeSkinId || DEFAULT_SKIN_ID}
                    onChange={(event) => changeSetting("skin", event.target.value)}
                  >
                    {availableSkins.map((s) => (
                      <option key={s.id} value={s.id}>
                        {s.name}
                      </option>
                    ))}
                  </select>
                </label>
              );
            })()}
            {currentSkin?.id === "sleeve" && (
              <label className="settings-checkbox">
                <input
                  type="checkbox"
                  aria-label="Match the album sleeve"
                  checked={settings.match_album_sleeve ?? true}
                  onChange={(event) => changeSetting("match_album_sleeve", event.target.checked)}
                />
                Match the album sleeve
              </label>
            )}
            {currentSkin?.supportsThemes === false ? (
              <label>
                Theme
                <select disabled value="dark" aria-label="Theme">
                  <option value="dark">Dark (enforced by {currentSkin.name})</option>
                </select>
              </label>
            ) : (
              <label>
                Theme
                <select
                  value={settings.theme || "system"}
                  onChange={(event) => changeSetting("theme", event.target.value)}
                >
                  <option value="light">Light</option>
                  <option value="dark">Dark</option>
                  <option value="system">System Default</option>
                </select>
              </label>
            )}
            <div className="settings-accent-field">
              <span className="settings-field-label" id="accent-colour-label">
                Accent colour
              </span>
              <div
                role="radiogroup"
                aria-labelledby="accent-colour-label"
                style={{ display: "flex", flexWrap: "wrap", gap: "8px", marginTop: "6px" }}
              >
                {ACCENT_PRESETS.map((preset) => {
                  const selected = (settings.accent_color || "blue_monday") === preset.id;
                  return (
                    <button
                      key={preset.id}
                      type="button"
                      role="radio"
                      aria-checked={selected}
                      aria-label={preset.name}
                      title={preset.name}
                      onClick={() => changeSetting("accent_color", preset.id)}
                      style={{
                        width: "32px",
                        height: "32px",
                        borderRadius: "50%",
                        backgroundColor: preset.hex,
                        border: selected
                          ? "2px solid var(--color-ink)"
                          : "1px solid var(--color-border)",
                        outline: selected ? "2px solid var(--color-surface)" : "none",
                        outlineOffset: "-4px",
                        cursor: "pointer",
                        padding: 0,
                      }}
                    />
                  );
                })}
              </div>
            </div>
            <label>
              Default date range
              <select
                value={settings.default_date_range}
                onChange={(event) => changeSetting("default_date_range", event.target.value)}
              >
                <option value="last.week">Last 7 days</option>
                <option value="last.month">Last month</option>
                <option value="last.year">Last year</option>
                <option value="all.time">All time</option>
              </select>
            </label>
            <label>
              Default page size
              <select
                value={settings.default_page_size}
                onChange={(event) => changeSetting("default_page_size", Number(event.target.value))}
              >
                {PAGE_SIZE_OPTIONS.map((size) => (
                  <option key={size} value={size}>
                    {size}
                  </option>
                ))}
              </select>
            </label>
            <label className="settings-checkbox">
              <input
                type="checkbox"
                checked={settings.show_artwork}
                onChange={(event) => changeSetting("show_artwork", event.target.checked)}
              />
              Show artwork
            </label>
            <label className="settings-checkbox">
              <input
                type="checkbox"
                checked={settings.show_source_badges}
                onChange={(event) => changeSetting("show_source_badges", event.target.checked)}
              />
              Show source badges
            </label>
            <label>
              Scrobble timestamp style
              <select
                value={settings.timestamp_mode}
                onChange={(event) => changeSetting("timestamp_mode", event.target.value)}
              >
                <option value="relative">Relative until 24 hours</option>
                <option value="absolute">Always show date and time</option>
              </select>
            </label>
            {status === "saving" && <p role="status">Saving...</p>}
            {status === "saved" && <p role="status">Saved</p>}
          </div>

          <section className="settings-form" aria-labelledby="jukebox-settings-heading">
            <h2 id="jukebox-settings-heading">Album Jukebox</h2>
            <p>
              Choose where the Album Jukebox draws its catalogue from when spinning for whole-album
              listening sessions.
            </p>
            <label>
              Album catalogue source
              <select
                value={settings.jukebox_source || "spotify_saved"}
                onChange={(event) => changeSetting("jukebox_source", event.target.value)}
              >
                <option value="spotify_saved">Spotify Saved / Favourited Albums (Default)</option>
                <option value="library_archive">Library Archive (Top Scrobbled Albums)</option>
              </select>
            </label>
            {settings.jukebox_source === "library_archive" && (
              <label style={{ marginTop: "1rem" }}>
                Archive depth (top albums)
                <select
                  value={settings.jukebox_archive_limit || 100}
                  onChange={(event) =>
                    changeSetting("jukebox_archive_limit", Number(event.target.value))
                  }
                >
                  <option value={100}>Top 100</option>
                  <option value={150}>Top 150</option>
                  <option value={200}>Top 200</option>
                  <option value={250}>Top 250</option>
                  <option value={300}>Top 300</option>
                </select>
              </label>
            )}
            {status === "saving" && <p role="status">Saving...</p>}
            {status === "saved" && <p role="status">Saved</p>}

            <hr style={{ margin: "1.25rem 0", borderColor: "var(--color-border)" }} />
            <h3>Voice &amp; Phone Shortcut (Android Auto / Driving)</h3>
            <p>
              Generate a personal shortcut token to spin the Jukebox hands-free from your phone
              (e.g. Android HTTP Shortcuts or Google Assistant) and start playback on Spotify
              Connect.
            </p>
            <div
              style={{ display: "flex", gap: "0.75rem", flexWrap: "wrap", alignItems: "center" }}
            >
              <button
                type="button"
                disabled={shortcutBusy}
                onClick={async () => {
                  if (!session?.accessToken) return;
                  setShortcutBusy(true);
                  setShortcutError("");
                  setShortcutCopied("");
                  try {
                    const res = await generateJukeboxShortcutToken({ token: session.accessToken });
                    setShortcutToken(res.token || "");
                    setSettings((prev) =>
                      prev ? { ...prev, has_jukebox_shortcut_token: true } : prev
                    );
                  } catch (err) {
                    setShortcutError(err?.message || "Failed to generate shortcut token");
                  } finally {
                    setShortcutBusy(false);
                  }
                }}
              >
                {settings.has_jukebox_shortcut_token
                  ? "Rotate shortcut token"
                  : "Generate shortcut token"}
              </button>
              {settings.has_jukebox_shortcut_token && (
                <button
                  type="button"
                  disabled={shortcutBusy}
                  onClick={async () => {
                    if (!session?.accessToken) return;
                    setShortcutBusy(true);
                    setShortcutError("");
                    setShortcutCopied("");
                    try {
                      await revokeJukeboxShortcutToken({ token: session.accessToken });
                      setShortcutToken("");
                      setSettings((prev) =>
                        prev ? { ...prev, has_jukebox_shortcut_token: false } : prev
                      );
                    } catch (err) {
                      setShortcutError(err?.message || "Failed to revoke shortcut token");
                    } finally {
                      setShortcutBusy(false);
                    }
                  }}
                >
                  Revoke token
                </button>
              )}
            </div>
            {shortcutError && (
              <p role="alert" style={{ color: "#E11D48", marginTop: "0.5rem" }}>
                {shortcutError}
              </p>
            )}
            {shortcutToken && (
              <div
                style={{
                  marginTop: "0.75rem",
                  padding: "0.75rem",
                  border: "1px solid var(--color-border)",
                  borderRadius: "6px",
                }}
              >
                <p style={{ margin: "0 0 0.5rem", fontWeight: 600 }}>
                  Copy this token now (shown once):
                </p>
                <code style={{ display: "block", wordBreak: "break-all", marginBottom: "0.5rem" }}>
                  {shortcutToken}
                </code>
                <div
                  style={{
                    display: "flex",
                    gap: "0.5rem",
                    flexWrap: "wrap",
                    marginBottom: "0.75rem",
                  }}
                >
                  <button
                    type="button"
                    onClick={() => {
                      navigator.clipboard?.writeText(shortcutToken);
                      setShortcutCopied("token");
                    }}
                  >
                    {shortcutCopied === "token" ? "Copied token!" : "Copy token"}
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      navigator.clipboard?.writeText(window.location.origin);
                      setShortcutCopied("server");
                    }}
                  >
                    {shortcutCopied === "server" ? "Copied Server URL!" : "Copy Server URL"}
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      navigator.clipboard?.writeText(
                        `${window.location.origin}${API_BASE_URL}/jukebox/roll-and-play`
                      );
                      setShortcutCopied("url");
                    }}
                  >
                    {shortcutCopied === "url" ? "Copied URL!" : "Copy URL"}
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      navigator.clipboard?.writeText('{"source": "library"}');
                      setShortcutCopied("body");
                    }}
                  >
                    {shortcutCopied === "body" ? "Copied JSON!" : "Copy JSON"}
                  </button>
                </div>
                <p style={{ margin: "0 0 0.25rem", fontSize: "0.9rem" }}>
                  <strong>Android Auto APK Server URL:</strong>{" "}
                  <code>{window.location.origin}</code> (root address only, without{" "}
                  <code>/jukebox/roll-and-play</code>)
                </p>
                <p style={{ margin: "0 0 0.25rem", fontSize: "0.9rem" }}>
                  <strong>HTTP / Apple Shortcuts POST URL:</strong>{" "}
                  <code>{`${window.location.origin}${API_BASE_URL}/jukebox/roll-and-play`}</code>
                </p>
                <p style={{ margin: "0.25rem 0", fontSize: "0.9rem" }}>
                  <strong>Headers:</strong> <code>X-Jukebox-Token: &lt;your-token&gt;</code> and{" "}
                  <code>Content-Type: application/json</code>
                </p>
                <p style={{ margin: "0.25rem 0", fontSize: "0.9rem" }}>
                  <strong>JSON Body:</strong> <code>{`{"source": "library"}`}</code> (or{" "}
                  <code>"1001"</code>, <code>"rough_trade"</code>, <code>"song"</code>)
                </p>
                <p
                  style={{ margin: "0.5rem 0 0", fontSize: "0.85rem", color: "var(--color-muted)" }}
                >
                  For the <strong>Scrobbler Jukebox</strong> Android Auto APK, also tick{" "}
                  <strong>Unknown sources</strong> in Android Auto{" "}
                  <strong>Developer settings</strong> so it appears in{" "}
                  <strong>Customise launcher</strong>. In Android HTTP Shortcuts, use a{" "}
                  <strong>Regular Shortcut</strong> (Response: <strong>Toast</strong>). If your
                  server uses Cloudflare Access, add <code>CF-Access-Client-Id</code> and{" "}
                  <code>CF-Access-Client-Secret</code> and tap <strong>Reconnect Spotify</strong>{" "}
                  under <strong>Settings → Scrobble</strong>.
                </p>
              </div>
            )}
          </section>

          <HomeCitySection
            token={session?.accessToken}
            savedCity={settings?.home_city || null}
            onChanged={(homeCity) =>
              setSettings((prev) => (prev ? { ...prev, home_city: homeCity } : prev))
            }
          />
        </>
      )}
      {activeTab === "views" && settings && (
        <div
          className="settings-form"
          role="tabpanel"
          id="settings-panel-views"
          aria-labelledby="settings-tab-views"
        >
          <label>
            Default library view
            <select
              value={settings.default_library_view}
              onChange={(event) => changeSetting("default_library_view", event.target.value)}
            >
              <option value="list">List</option>
              <option value="grid">Grid</option>
            </select>
          </label>
          <label>
            Default visible amount per page
            <select
              value={settings.default_page_size}
              onChange={(event) => changeSetting("default_page_size", Number(event.target.value))}
            >
              {PAGE_SIZE_OPTIONS.map((size) => (
                <option key={size} value={size}>
                  {size}
                </option>
              ))}
            </select>
          </label>
          {CATEGORY_VIEW_OPTIONS.map(({ key, name, viewKey, sizeKey }) => (
            <Fragment key={key}>
              <label>
                {name} view
                <select
                  value={settings[viewKey] || settings.default_library_view}
                  onChange={(event) => changeSetting(viewKey, event.target.value)}
                >
                  <option value="list">List</option>
                  <option value="grid">Grid</option>
                </select>
              </label>
              <label>
                {name} per page
                <select
                  value={settings[sizeKey] ?? ""}
                  onChange={(event) =>
                    changeSetting(sizeKey, event.target.value ? Number(event.target.value) : null)
                  }
                >
                  <option value="">Default ({settings.default_page_size})</option>
                  {PAGE_SIZE_OPTIONS.map((size) => (
                    <option key={size} value={size}>
                      {size}
                    </option>
                  ))}
                </select>
              </label>
            </Fragment>
          ))}
          {status === "saving" && <p role="status">Saving...</p>}
          {status === "saved" && <p role="status">Saved</p>}
        </div>
      )}
      {activeTab === "scrobble" && (
        <div
          className="settings-form"
          role="tabpanel"
          id="settings-panel-scrobble"
          aria-labelledby="settings-tab-scrobble"
        >
          {scrobbleSettings ? (
            <>
              <label className="settings-checkbox">
                <input
                  type="checkbox"
                  checked={scrobbleSettings.strip_remaster_tags}
                  onChange={(event) =>
                    changeScrobbleSetting("strip_remaster_tags", event.target.checked)
                  }
                />
                Strip remaster tags (e.g. "(Remastered)", "[Live]") from track titles
              </label>
              <label>
                Poll frequency
                <select
                  value={scrobbleSettings.poll_interval_minutes}
                  onChange={(event) =>
                    changeScrobbleSetting("poll_interval_minutes", Number(event.target.value))
                  }
                >
                  {POLL_INTERVAL_OPTIONS.map((minutes) => (
                    <option key={minutes} value={minutes}>
                      Every {minutes} minutes
                    </option>
                  ))}
                </select>
              </label>
              <label className="settings-checkbox">
                <input
                  type="checkbox"
                  checked={scrobbleSettings.realtime_sync_enabled}
                  onChange={(event) =>
                    changeScrobbleSetting("realtime_sync_enabled", event.target.checked)
                  }
                />
                Enable Real-time Scrobbling (requires Spotify Premium, polls every 10s)
              </label>
              {scrobbleSettings.realtime_sync_enabled && (
                <label style={{ marginLeft: "1.5rem" }}>
                  Scrobble completion threshold
                  <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
                    <input
                      type="range"
                      min="1"
                      max="100"
                      value={scrobbleSettings.scrobble_threshold_percent}
                      onChange={(event) =>
                        changeScrobbleSetting(
                          "scrobble_threshold_percent",
                          Number(event.target.value)
                        )
                      }
                    />
                    <span>{scrobbleSettings.scrobble_threshold_percent}%</span>
                  </div>
                  <small className="panel-meta">
                    Track will scrobble immediately when this percentage of its duration is played.
                  </small>
                </label>
              )}
              {scrobbleStatus === "saving" && <p role="status">Saving...</p>}
              {scrobbleStatus === "saved" && <p role="status">Saved</p>}

              <div
                style={{
                  marginTop: "1.5rem",
                  padding: "1rem",
                  backgroundColor: "var(--color-surface)",
                  border: "0.5px solid var(--color-border)",
                  borderRadius: "var(--radius-sm)",
                }}
              >
                <div
                  style={{
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                    flexWrap: "wrap",
                    gap: "0.75rem",
                  }}
                >
                  <div>
                    <strong style={{ display: "block", fontSize: "0.95rem" }}>
                      Spotify Permissions & Account
                    </strong>
                    <p
                      style={{
                        margin: "0.25rem 0 0 0",
                        fontSize: "0.85rem",
                        color: "var(--color-muted)",
                      }}
                    >
                      Update Spotify authorisation to ensure liking, playlists, and scrobbling
                      permissions are up-to-date.
                    </p>
                  </div>
                  <button
                    type="button"
                    className="button button-primary"
                    style={{ fontSize: "0.85rem", padding: "0.45rem 1rem" }}
                    onClick={reconnectSpotify}
                    disabled={reconnectingSpotify}
                  >
                    {reconnectingSpotify ? "Connecting..." : "Reconnect Spotify"}
                  </button>
                </div>
                {reconnectError && (
                  <p
                    style={{
                      color: "var(--color-danger)",
                      fontSize: "0.85rem",
                      marginTop: "0.5rem",
                    }}
                  >
                    {reconnectError}
                  </p>
                )}
              </div>
            </>
          ) : (
            <p className="panel-meta">Loading scrobble settings...</p>
          )}

          {session?.accessToken && (
            <div
              style={{
                marginTop: "2rem",
                paddingTop: "1.5rem",
                borderTop: "0.5px solid var(--color-border)",
                maxWidth: "100%",
                boxSizing: "border-box",
              }}
            >
              <div
                className="segmented-tabs"
                role="tablist"
                style={{ marginBottom: "1.25rem", maxWidth: "100%" }}
              >
                <button
                  type="button"
                  role="tab"
                  aria-selected={scrobbleToolMode === "bbc"}
                  className={scrobbleToolMode === "bbc" ? "segmented-tab active" : "segmented-tab"}
                  onClick={() => setScrobbleToolMode("bbc")}
                >
                  Radio / BBC Sounds
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={scrobbleToolMode === "live_radio"}
                  className={
                    scrobbleToolMode === "live_radio" ? "segmented-tab active" : "segmented-tab"
                  }
                  onClick={() => setScrobbleToolMode("live_radio")}
                >
                  Live Radio
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={scrobbleToolMode === "youtube"}
                  className={
                    scrobbleToolMode === "youtube" ? "segmented-tab active" : "segmented-tab"
                  }
                  onClick={() => setScrobbleToolMode("youtube")}
                >
                  YouTube Concerts
                </button>
              </div>

              {scrobbleToolMode === "bbc" && <ScopeCreepTools />}
              {scrobbleToolMode === "live_radio" && <LiveRadioTools />}
              {scrobbleToolMode === "youtube" && <YouTubeScrobblerTools />}
            </div>
          )}
        </div>
      )}
      {activeTab === "data" && session?.accessToken && (
        <section
          className="settings-form"
          role="tabpanel"
          id="settings-panel-data"
          aria-labelledby="settings-tab-data"
        >
          <div style={{ marginBottom: "1rem" }}>
            <h3 style={{ fontSize: "1rem", marginBottom: "0.5rem" }}>Liked Songs</h3>
            {scrobbleSettings?.liked_tracks_sync_enabled ? (
              <p className="notice">
                Liked songs sync is active
                {scrobbleSettings.liked_tracks_backfill_in_progress
                  ? " (catching up on your existing library)"
                  : ""}
                .
              </p>
            ) : (
              <>
                <p className="notice" style={{ marginBottom: "0.5rem" }}>
                  This only needs to be pressed once — your liked songs will keep syncing
                  automatically after that, roughly daily.
                </p>
                <button
                  type="button"
                  className="secondary-button"
                  disabled={likedSyncStatus === "saving"}
                  onClick={triggerLikedTracksSync}
                >
                  {likedSyncStatus === "saving" ? "Starting..." : "Sync Liked Songs"}
                </button>
                {likedSyncStatus === "error" && (
                  <p className="notice notice-error" role="alert">
                    Could not start liked-songs sync.
                  </p>
                )}
              </>
            )}
          </div>
          <div
            style={{
              marginBottom: "1.5rem",
              paddingBottom: "1.5rem",
              borderBottom: "0.5px solid var(--color-border)",
            }}
          >
            <h3 style={{ fontSize: "1rem", marginBottom: "0.5rem" }}>Import Listening History</h3>
            <p className="notice" style={{ marginBottom: "1rem" }}>
              Select one or more Spotify JSON exports (<code>Streaming_History_Audio_*.json</code>,{" "}
              <code>endsong*.json</code>), YouTube Music <code>watch-history.json</code>, or
              prep-script <code>*_processed.json</code> files.
            </p>
            <HistoryImportPanel token={session.accessToken} />
          </div>
          <div style={{ marginBottom: "1rem" }}>
            <h3 style={{ fontSize: "1rem", marginBottom: "0.5rem" }}>Backfill Missing Artwork</h3>
            <p className="notice" style={{ marginBottom: "1rem" }}>
              Scan your library for missing artwork and attempt to fill it in from Deezer and
              iTunes.
            </p>
            {backfillState === "running" && backfillProgress && (
              <ImportProgressBar progress={backfillProgress} />
            )}
            {backfillState === "complete" && backfillProgress?.summary && (
              <div style={{ marginBottom: "1rem" }}>
                <p
                  role="status"
                  style={{ color: "var(--color-primary)", marginBottom: "0.5rem", fontWeight: 500 }}
                >
                  Backfill complete! Updated {backfillProgress.summary.inserted} tracks. (Skipped{" "}
                  {backfillProgress.summary.skipped} not found)
                </p>
                {backfillProgress.updated_tracks && backfillProgress.updated_tracks.length > 0 && (
                  <details className="import-errors-details" style={{ marginBottom: "0.5rem" }}>
                    <summary>View {backfillProgress.updated_tracks.length} updated tracks</summary>
                    <ul className="import-errors-list">
                      {backfillProgress.updated_tracks.map((track, i) => (
                        <li key={i}>{track}</li>
                      ))}
                    </ul>
                  </details>
                )}
                {backfillProgress.errors && backfillProgress.errors.length > 0 && (
                  <details className="import-errors-details">
                    <summary>View {backfillProgress.errors.length} skipped tracks</summary>
                    <ul className="import-errors-list">
                      {backfillProgress.errors.map((track, i) => (
                        <li key={i}>{track}</li>
                      ))}
                    </ul>
                  </details>
                )}
              </div>
            )}
            {backfillState === "error" && (
              <p className="notice notice-error" role="alert" style={{ marginBottom: "1rem" }}>
                An error occurred during backfill.
              </p>
            )}
            <div style={{ display: "flex", gap: "1rem" }}>
              <button
                type="button"
                className="secondary-button"
                disabled={backfillState === "running"}
                onClick={triggerArtworkBackfill}
              >
                {backfillState === "running" ? "Backfilling..." : "Backfill Missing Artwork"}
              </button>
              {backfillState === "running" && (
                <button type="button" className="danger-button" onClick={cancelBackfill}>
                  Cancel
                </button>
              )}
            </div>

            <div
              style={{
                marginTop: "2rem",
                paddingTop: "1.5rem",
                borderTop: "0.5px solid var(--color-border)",
              }}
            >
              <h3 style={{ fontSize: "1rem", marginBottom: "0.5rem" }}>Export Listening History</h3>
              <p className="notice" style={{ marginBottom: "1rem" }}>
                Download your complete listening timeline as a CSV (spreadsheet-ready) or JSON file.
                Your data remains fully under your ownership.
              </p>
              {exportError && (
                <p className="notice notice-error" role="alert" style={{ marginBottom: "1rem" }}>
                  {exportError}
                </p>
              )}
              <div style={{ display: "flex", gap: "1rem", flexWrap: "wrap" }}>
                <button
                  type="button"
                  className="secondary-button"
                  disabled={exportingFormat !== null}
                  onClick={() => handleExport("csv")}
                >
                  {exportingFormat === "csv" ? "Preparing CSV..." : "Download CSV"}
                </button>
                <button
                  type="button"
                  className="secondary-button"
                  disabled={exportingFormat !== null}
                  onClick={() => handleExport("json")}
                >
                  {exportingFormat === "json" ? "Preparing JSON..." : "Download JSON"}
                </button>
              </div>
            </div>
          </div>

          <BlockedItemsSection blocks={blocks} error={blocksError} onUnblock={unblock} />
        </section>
      )}
      {activeTab === "notifications" && settings && (
        <section
          className="settings-form"
          role="tabpanel"
          id="settings-panel-notifications"
          aria-labelledby="settings-tab-notifications"
        >
          <h3 style={{ fontSize: "1rem", marginBottom: "0.5rem" }}>Recent Alerts</h3>
          <div
            style={{
              marginBottom: "2rem",
              paddingBottom: "1.5rem",
              borderBottom: "0.5px solid var(--color-border)",
            }}
          >
            <div
              style={{
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                marginBottom: "0.75rem",
              }}
            >
              <span className="panel-meta" style={{ margin: 0 }}>
                Recent Activity
              </span>
              {notifications.length > 0 && (
                <button
                  type="button"
                  className="button button-ghost"
                  style={{ textTransform: "none", fontSize: "0.8rem", padding: "4px 8px" }}
                  onClick={async () => {
                    if (!session?.accessToken) return;
                    try {
                      await clearNotifications({ token: session.accessToken, readOnly: true });
                      setNotifications((prev) => prev.filter((n) => !n.is_read));
                    } catch (err) {
                      console.error("Failed to clear read notifications", err);
                    }
                  }}
                >
                  Clear read notifications
                </button>
              )}
            </div>

            {notificationsLoading && <p className="panel-meta">Loading notifications...</p>}
            {!notificationsLoading && notifications.length === 0 && (
              <p className="panel-meta">No recent notifications.</p>
            )}
            {!notificationsLoading && notifications.length > 0 && (
              <ul style={{ listStyle: "none", padding: 0, margin: 0 }}>
                {notifications.map((n) => (
                  <li
                    key={n.id}
                    style={{
                      padding: "0.75rem",
                      backgroundColor: n.is_read ? "transparent" : "var(--color-surface)",
                      borderRadius: "4px",
                      marginBottom: "0.5rem",
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "flex-start",
                      border: "1px solid var(--color-border)",
                    }}
                  >
                    <div style={{ flexGrow: 1, minWidth: 0 }}>
                      <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
                        <span style={{ fontWeight: "bold" }}>{n.title}</span>
                        {n.link && (
                          <Link
                            to={n.link}
                            style={{
                              fontSize: "0.75rem",
                              color: "var(--color-primary)",
                              textDecoration: "underline",
                            }}
                          >
                            View
                          </Link>
                        )}
                      </div>
                      <div style={{ fontSize: "0.9rem", marginTop: "0.25rem" }}>{n.message}</div>
                      <div
                        style={{
                          fontSize: "0.8rem",
                          color: "var(--color-meta)",
                          marginTop: "0.25rem",
                        }}
                      >
                        {new Date(n.created_at).toLocaleString()}
                      </div>
                    </div>
                    <button
                      type="button"
                      aria-label="Delete notification"
                      title="Delete"
                      style={{
                        background: "none",
                        border: "none",
                        color: "var(--color-meta)",
                        cursor: "pointer",
                        fontSize: "1.1rem",
                        lineHeight: 1,
                        padding: "0 0 0 8px",
                      }}
                      onClick={async () => {
                        if (!session?.accessToken) return;
                        try {
                          await deleteNotification({
                            token: session.accessToken,
                            notificationId: n.id,
                          });
                          setNotifications((prev) => prev.filter((item) => item.id !== n.id));
                        } catch (err) {
                          console.error("Failed to delete notification", err);
                        }
                      }}
                    >
                      &times;
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>

          <h3 style={{ fontSize: "1rem", marginBottom: "0.5rem" }}>Notification Preferences</h3>
          <label className="settings-checkbox">
            <input
              type="checkbox"
              checked={settings.notify_recaps}
              onChange={(event) => changeSetting("notify_recaps", event.target.checked)}
            />
            Recaps & Insights (Weekly/Monthly summaries)
          </label>

          {settings.notify_recaps && (
            <label style={{ marginLeft: "1.5rem", marginBottom: "1rem", display: "block" }}>
              Recap Frequency
              <select
                value={settings.recap_frequency}
                onChange={(event) => changeSetting("recap_frequency", event.target.value)}
              >
                <option value="daily">Daily</option>
                <option value="weekly">Weekly</option>
                <option value="monthly">Monthly</option>
              </select>
            </label>
          )}

          <label className="settings-checkbox">
            <input
              type="checkbox"
              checked={settings.notify_milestones}
              onChange={(event) => changeSetting("notify_milestones", event.target.checked)}
            />
            Personal Milestones & Streaks
          </label>
          <label className="settings-checkbox">
            <input
              type="checkbox"
              checked={Boolean(settings.friend_digest_enabled)}
              onChange={(event) => changeSetting("friend_digest_enabled", event.target.checked)}
            />
            Weekly friend activity digest (opt-in)
          </label>
          <label className="settings-checkbox">
            <input
              type="checkbox"
              checked={settings.notify_system}
              onChange={(event) => changeSetting("notify_system", event.target.checked)}
            />
            System & Health Alerts
          </label>

          <DevicePushSection token={session.accessToken} />
        </section>
      )}
      {activeTab === "guide" && (
        <div role="tabpanel" id="settings-panel-guide" aria-labelledby="settings-tab-guide">
          <UserGuideSection />
        </div>
      )}
      {activeTab === "faq" && (
        <div role="tabpanel" id="settings-panel-faq" aria-labelledby="settings-tab-faq">
          <FaqSection />
        </div>
      )}
      {activeTab === "danger" && session?.accessToken && (
        <section
          className="settings-form settings-danger-zone"
          role="tabpanel"
          id="settings-panel-danger"
          aria-labelledby="settings-tab-danger"
        >
          <p className="notice notice-warning" style={{ marginBottom: "1rem" }}>
            Deleting scrobbles removes them permanently from your library. This cannot be undone.
          </p>

          <h3 style={{ fontSize: "1rem", marginBottom: "0.5rem" }}>Delete Scrobbles</h3>

          <div style={{ marginBottom: "1rem" }}>
            <label>
              <input
                type="radio"
                name="deleteMode"
                value="source"
                checked={deleteMode === "source"}
                onChange={() => setDeleteMode("source")}
              />
              By Source
            </label>
            <label style={{ marginLeft: "1rem" }}>
              <input
                type="radio"
                name="deleteMode"
                value="date"
                checked={deleteMode === "date"}
                onChange={() => setDeleteMode("date")}
              />
              By Date Range
            </label>
            <label style={{ marginLeft: "1rem" }}>
              <input
                type="radio"
                name="deleteMode"
                value="batch"
                checked={deleteMode === "batch"}
                onChange={() => setDeleteMode("batch")}
              />
              By Import Batch
            </label>
          </div>

          <div style={{ marginBottom: "1rem" }}>
            {deleteMode === "source" && (
              <label>
                Select Source:
                <select
                  value={deleteSource}
                  onChange={(e) => setDeleteSource(e.target.value)}
                  style={{ marginLeft: "0.5rem" }}
                >
                  <option value="youtube">YouTube</option>
                  <option value="spotify">Spotify</option>
                </select>
              </label>
            )}

            {deleteMode === "date" && (
              <div style={{ display: "flex", gap: "1rem" }}>
                <label>
                  Start Date:
                  <input
                    type="date"
                    value={deleteStartDate}
                    onChange={(e) => setDeleteStartDate(e.target.value)}
                    style={{ marginLeft: "0.5rem" }}
                  />
                </label>
                <label>
                  End Date:
                  <input
                    type="date"
                    value={deleteEndDate}
                    onChange={(e) => setDeleteEndDate(e.target.value)}
                    style={{ marginLeft: "0.5rem" }}
                  />
                </label>
              </div>
            )}

            {deleteMode === "batch" && (
              <label>
                Select Batch:
                <select
                  value={deleteBatch}
                  onChange={(e) => setDeleteBatch(e.target.value)}
                  style={{ marginLeft: "0.5rem", width: "100%" }}
                >
                  <option value="">-- Select a batch --</option>
                  {importBatches.map((b) => (
                    <option key={batchKey(b)} value={batchKey(b)}>
                      {b.source} - {b.count} scrobbles ({new Date(b.batch_time).toLocaleString()})
                    </option>
                  ))}
                </select>
              </label>
            )}
          </div>

          {advancedDeleteError && (
            <p className="notice notice-error" role="alert" style={{ marginBottom: "1rem" }}>
              {advancedDeleteError}
            </p>
          )}
          {advancedDeleteState.startsWith("deleted:") && (
            <p role="status" style={{ marginBottom: "1rem", color: "var(--color-primary)" }}>
              Deleted {advancedDeleteState.split(":")[1]} scrobbles successfully.
            </p>
          )}

          <button
            type="button"
            className="danger-button"
            disabled={advancedDeleteState === "deleting"}
            onClick={promptAdvancedDelete}
          >
            {advancedDeleteState === "deleting" ? "Deleting..." : "Delete Scrobbles"}
          </button>
        </section>
      )}
      <ConfirmDeleteModal
        isOpen={confirmModalOpen}
        title="Permanently Delete Scrobbles"
        description={deletePendingDesc}
        warningText="This action is permanent and cannot be undone. All matching scrobbles will be permanently removed from your library."
        confirmWord="DELETE"
        confirmButtonText="Delete Scrobbles"
        isBusy={advancedDeleteState === "deleting"}
        onConfirm={executeConfirmedDelete}
        onCancel={() => {
          setConfirmModalOpen(false);
          setDeletePendingParams(null);
        }}
      />
      <p className="page-link">
        <Link to="/profile">Back to profile</Link>
      </p>
    </AnalyticsPage>
  );
}
