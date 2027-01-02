import { useEffect, useMemo, useState } from "react";
import { readSession } from "../session";
import { enqueueScrobble } from "../utils/offlineScrobbleQueue";

const LAST_STATION_KEY = "live-radio-last-station";
const DEFAULT_STATION_SLUG = "absolute_90s";

const FALLBACK_GROUPS = [
  {
    group: "BBC Radio",
    stations: [
      { slug: "bbc_6music", name: "BBC Radio 6 Music", is_default: false },
      {
        slug: "bbc_radio_six_indie_forever",
        name: "BBC Radio 6 Music Indie Forever",
        is_default: false,
      },
      { slug: "bbc_radio_one_anthems", name: "BBC Radio 1 Anthems", is_default: false },
    ],
  },
  {
    group: "Absolute Radio Network",
    stations: [
      { slug: "absolute_radio", name: "Absolute Radio", is_default: false },
      { slug: "absolute_80s", name: "Absolute Radio 80s", is_default: false },
      { slug: "absolute_90s", name: "Absolute Radio 90s", is_default: true },
      { slug: "absolute_00s", name: "Absolute Radio 00s", is_default: false },
      { slug: "absolute_10s", name: "Absolute Radio 10s", is_default: false },
      { slug: "absolute_20s", name: "Absolute Radio 20s", is_default: false },
      { slug: "absolute_classic_rock", name: "Absolute Classic Rock", is_default: false },
      { slug: "absolute_indie_disco", name: "Absolute Radio Indie Disco", is_default: false },
      {
        slug: "absolute_havent_heard",
        name: "Absolute Radio Haven't Heard It for Ages",
        is_default: false,
      },
    ],
  },
];

function getLondonTodayDate() {
  try {
    return new Intl.DateTimeFormat("en-CA", {
      timeZone: "Europe/London",
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
    }).format(new Date());
  } catch {
    return new Date().toISOString().slice(0, 10);
  }
}

function formatLondonTime(isoString) {
  if (!isoString) return "";
  try {
    return new Intl.DateTimeFormat("en-GB", {
      timeZone: "Europe/London",
      hour: "2-digit",
      minute: "2-digit",
      hour12: false,
    }).format(new Date(isoString));
  } catch {
    return isoString;
  }
}

async function parseResponse(response, fallbackMsg) {
  let data;
  try {
    data = await response.json();
  } catch {
    throw new Error(`${fallbackMsg} (status ${response.status || "unknown"})`);
  }
  if (!response.ok) {
    throw new Error(data?.detail || fallbackMsg);
  }
  return data;
}

export default function LiveRadioTools() {
  const [stationGroups, setStationGroups] = useState(FALLBACK_GROUPS);
  const [stationSlug, setStationSlug] = useState(() => {
    try {
      return localStorage.getItem(LAST_STATION_KEY) || DEFAULT_STATION_SLUG;
    } catch {
      return DEFAULT_STATION_SLUG;
    }
  });
  const [date, setDate] = useState(getLondonTodayDate);
  const [startTime, setStartTime] = useState("09:00");
  const [endTime, setEndTime] = useState("12:00");

  const [fetching, setFetching] = useState(false);
  const [actionLoading, setActionLoading] = useState(false);
  const [resultData, setResultData] = useState(null);
  const [selectedIds, setSelectedIds] = useState(new Set());
  const [playlistTitle, setPlaylistTitle] = useState("");
  const [error, setError] = useState(null);
  const [scrobbleResult, setScrobbleResult] = useState(null);
  const [playlistResult, setPlaylistResult] = useState(null);

  useEffect(() => {
    let active = true;
    const loadStations = async () => {
      try {
        const session = readSession();
        if (!session?.accessToken) return;
        const apiBase = import.meta.env.VITE_API_BASE_URL || "";
        const res = await fetch(`${apiBase}/tools/live-radio/stations`, {
          headers: { Authorization: `Bearer ${session.accessToken}` },
        });
        const data = await parseResponse(res, "Failed to load stations");
        if (!active || !Array.isArray(data.groups) || data.groups.length === 0) return;
        setStationGroups(data.groups);
        const allSlugs = new Set(data.groups.flatMap((g) => g.stations.map((s) => s.slug)));
        setStationSlug((prev) =>
          allSlugs.has(prev) ? prev : data.default_station_slug || DEFAULT_STATION_SLUG
        );
      } catch {
        // Keep fallback station groups silently
      }
    };
    loadStations();
    return () => {
      active = false;
    };
  }, []);

  const handleStationChange = (nextSlug) => {
    setStationSlug(nextSlug);
    try {
      localStorage.setItem(LAST_STATION_KEY, nextSlug);
    } catch {
      // ignore storage errors
    }
  };

  const handleFetch = async (e) => {
    e.preventDefault();
    setError(null);
    setScrobbleResult(null);
    setPlaylistResult(null);

    if (!date) {
      setError("Please select a date.");
      return;
    }
    if (!startTime || !endTime || endTime <= startTime) {
      setError("End time must be after start time on the same day.");
      return;
    }

    setFetching(true);
    try {
      const session = readSession();
      const apiBase = import.meta.env.VITE_API_BASE_URL || "";
      const res = await fetch(`${apiBase}/tools/live-radio/fetch`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${session?.accessToken}`,
        },
        body: JSON.stringify({
          station_slug: stationSlug,
          date,
          start_time: startTime,
          end_time: endTime,
        }),
      });
      const data = await parseResponse(res, "Failed to fetch radio tracklist");
      setResultData(data);
      const tracks = data.tracks || [];
      setSelectedIds(new Set(tracks.map((t) => `${t.segment_id}:${t.played_at}`)));
      setPlaylistTitle(`${data.station_name} (${date} ${startTime}–${endTime})`);
    } catch (err) {
      setError(err.message);
      setResultData(null);
    } finally {
      setFetching(false);
    }
  };

  const trackKey = (t) => `${t.segment_id}:${t.played_at}`;

  const selectedTracks = useMemo(() => {
    if (!resultData?.tracks) return [];
    return resultData.tracks.filter((t) => selectedIds.has(trackKey(t)));
  }, [resultData, selectedIds]);

  const selectedSpotifyUris = useMemo(
    () => selectedTracks.map((t) => t.spotify_uri).filter(Boolean),
    [selectedTracks]
  );

  const toggleTrack = (key) => {
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
  };

  const toggleAll = () => {
    if (!resultData?.tracks) return;
    if (selectedIds.size === resultData.tracks.length) {
      setSelectedIds(new Set());
    } else {
      setSelectedIds(new Set(resultData.tracks.map(trackKey)));
    }
  };

  const handleScrobble = async () => {
    if (selectedTracks.length === 0) return;
    setError(null);
    setScrobbleResult(null);
    setActionLoading(true);
    const body = {
      station_slug: resultData.station_slug,
      tracks: selectedTracks.map((t) => ({
        segment_id: t.segment_id,
        artist: t.artist,
        title: t.title,
        album: t.album,
        played_at: t.played_at,
        duration_seconds: t.duration_seconds,
        artwork_url: t.artwork_url,
        spotify_uri: t.spotify_uri,
        timestamp_estimated: t.timestamp_estimated,
        show_title: t.show_title,
      })),
    };
    const queueForOffline = () => {
      enqueueScrobble({
        endpoint: "/tools/live-radio/scrobble",
        body,
        count: body.tracks.length,
      });
      setScrobbleResult({
        message: `Offline: queued ${body.tracks.length} track${body.tracks.length === 1 ? "" : "s"} for sync when back online.`,
      });
    };
    try {
      if (typeof navigator !== "undefined" && navigator.onLine === false) {
        queueForOffline();
        return;
      }
      const session = readSession();
      const apiBase = import.meta.env.VITE_API_BASE_URL || "";
      const res = await fetch(`${apiBase}/tools/live-radio/scrobble`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${session?.accessToken}`,
        },
        body: JSON.stringify(body),
      });
      const data = await parseResponse(res, "Failed to scrobble radio tracks");
      setScrobbleResult(data);
    } catch (err) {
      if (
        err instanceof TypeError ||
        (typeof navigator !== "undefined" && navigator.onLine === false)
      ) {
        queueForOffline();
      } else {
        setError(err.message);
      }
    } finally {
      setActionLoading(false);
    }
  };

  const handleCreatePlaylist = async () => {
    if (selectedSpotifyUris.length === 0) return;
    setError(null);
    setPlaylistResult(null);
    setActionLoading(true);
    try {
      const session = readSession();
      const apiBase = import.meta.env.VITE_API_BASE_URL || "";
      const res = await fetch(`${apiBase}/tools/scope-creep/playlist`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${session?.accessToken}`,
        },
        body: JSON.stringify({
          mode: "create",
          title: playlistTitle || `${resultData.station_name} Playlist`,
          spotify_uris: selectedSpotifyUris,
        }),
      });
      const data = await parseResponse(res, "Failed to create Spotify playlist");
      setPlaylistResult(data);
    } catch (err) {
      setError(err.message);
    } finally {
      setActionLoading(false);
    }
  };

  return (
    <div className="live-radio-tools">
      <p className="muted-copy" style={{ marginTop: 0, marginBottom: "1rem" }}>
        Fetch what played on Absolute Radio, BBC Radio 6 Music, BBC Radio 6 Music Indie Forever, or
        BBC Radio 1 Anthems during a UK time window (Europe/London), review the tracks, and scrobble
        them without duplicates.
      </p>

      <form
        onSubmit={handleFetch}
        style={{ display: "grid", gap: "0.9rem", marginBottom: "1.25rem" }}
      >
        <div className="form-group" style={{ marginBottom: 0 }}>
          <label htmlFor="live-radio-station" className="form-label">
            Radio Station
          </label>
          <select
            id="live-radio-station"
            className="form-input"
            value={stationSlug}
            onChange={(e) => handleStationChange(e.target.value)}
            disabled={fetching || actionLoading}
            style={{ width: "100%" }}
          >
            {stationGroups.map((group) => (
              <optgroup key={group.group} label={group.group}>
                {group.stations.map((s) => (
                  <option key={s.slug} value={s.slug}>
                    {s.name}
                  </option>
                ))}
              </optgroup>
            ))}
          </select>
        </div>

        <div className="form-group" style={{ marginBottom: 0 }}>
          <label htmlFor="live-radio-date" className="form-label">
            Date
          </label>
          <input
            id="live-radio-date"
            type="date"
            className="form-input"
            value={date}
            onChange={(e) => setDate(e.target.value)}
            disabled={fetching || actionLoading}
            style={{ width: "100%" }}
          />
        </div>

        <div
          style={{
            display: "grid",
            gridTemplateColumns: "1fr 1fr",
            gap: "0.75rem",
          }}
        >
          <div className="form-group" style={{ marginBottom: 0 }}>
            <label htmlFor="live-radio-start" className="form-label">
              From (UK Time)
            </label>
            <input
              id="live-radio-start"
              type="time"
              className="form-input"
              value={startTime}
              onChange={(e) => setStartTime(e.target.value)}
              disabled={fetching || actionLoading}
              style={{ width: "100%" }}
            />
          </div>

          <div className="form-group" style={{ marginBottom: 0 }}>
            <label htmlFor="live-radio-end" className="form-label">
              To (UK Time)
            </label>
            <input
              id="live-radio-end"
              type="time"
              className="form-input"
              value={endTime}
              onChange={(e) => setEndTime(e.target.value)}
              disabled={fetching || actionLoading}
              style={{ width: "100%" }}
            />
          </div>
        </div>

        <div>
          <button
            type="submit"
            className="button button-primary"
            disabled={fetching || actionLoading}
          >
            {fetching ? "Fetching tracklist..." : "Fetch Tracklist"}
          </button>
        </div>
      </form>

      {error && (
        <div
          role="alert"
          style={{
            marginBottom: "1rem",
            padding: "0.75rem 1rem",
            border: "1px solid var(--color-danger, #c62828)",
            borderRadius: "4px",
            color: "var(--color-danger, #c62828)",
          }}
        >
          {error}
        </div>
      )}

      {resultData && (
        <div>
          {resultData.warnings?.length > 0 && (
            <div
              style={{
                marginBottom: "1rem",
                padding: "0.75rem 1rem",
                border: "1px solid var(--color-border)",
                borderRadius: "4px",
                fontSize: "0.875rem",
              }}
            >
              {resultData.warnings.map((w, i) => (
                <div key={i}>{w}</div>
              ))}
            </div>
          )}

          {resultData.tracks.length === 0 ? (
            <p className="muted-copy">
              No tracks were found for {resultData.station_name} between {startTime} and {endTime}{" "}
              on {date}.
            </p>
          ) : (
            <>
              <div
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  flexWrap: "wrap",
                  gap: "0.5rem",
                  marginBottom: "0.75rem",
                }}
              >
                <strong>
                  {resultData.station_name} — {selectedIds.size} of {resultData.tracks.length}{" "}
                  tracks selected
                </strong>
                <button
                  type="button"
                  className="button"
                  onClick={toggleAll}
                  disabled={actionLoading}
                >
                  {selectedIds.size === resultData.tracks.length ? "Deselect All" : "Select All"}
                </button>
              </div>

              <div
                style={{
                  maxHeight: "360px",
                  overflowY: "auto",
                  border: "1px solid var(--color-border)",
                  borderRadius: "4px",
                  marginBottom: "1rem",
                }}
              >
                {resultData.tracks.map((track) => {
                  const key = trackKey(track);
                  const checked = selectedIds.has(key);
                  return (
                    <label
                      key={key}
                      style={{
                        display: "flex",
                        alignItems: "center",
                        gap: "0.75rem",
                        padding: "0.65rem 0.75rem",
                        borderBottom: "1px solid var(--color-border)",
                        cursor: "pointer",
                      }}
                    >
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() => toggleTrack(key)}
                        disabled={actionLoading}
                      />
                      {track.artwork_url && (
                        <img
                          src={track.artwork_url}
                          alt=""
                          loading="lazy"
                          decoding="async"
                          width={36}
                          height={36}
                          style={{ borderRadius: "3px", objectFit: "cover", flexShrink: 0 }}
                        />
                      )}
                      <div style={{ flex: 1, minWidth: 0 }}>
                        <div style={{ fontWeight: 600 }}>
                          {track.artist} — {track.title}
                        </div>
                        <div
                          className="muted-copy"
                          style={{
                            fontSize: "0.8rem",
                            display: "flex",
                            gap: "0.5rem",
                            flexWrap: "wrap",
                          }}
                        >
                          <span>{formatLondonTime(track.played_at)} UK</span>
                          {track.show_title && <span>• {track.show_title}</span>}
                          {track.timestamp_estimated && <span>• Estimated time</span>}
                        </div>
                      </div>
                      {track.spotify_uri && (
                        <span
                          style={{
                            fontSize: "0.75rem",
                            padding: "0.15rem 0.45rem",
                            border: "1px solid var(--color-border)",
                            borderRadius: "3px",
                            flexShrink: 0,
                          }}
                        >
                          Spotify Match
                        </span>
                      )}
                    </label>
                  );
                })}
              </div>

              <div
                style={{ display: "flex", gap: "0.75rem", flexWrap: "wrap", alignItems: "center" }}
              >
                <button
                  type="button"
                  className="button button-primary"
                  onClick={handleScrobble}
                  disabled={actionLoading || selectedTracks.length === 0}
                >
                  {actionLoading ? "Scrobbling..." : `Scrobble Selected (${selectedTracks.length})`}
                </button>

                {selectedSpotifyUris.length > 0 && (
                  <button
                    type="button"
                    className="button"
                    onClick={handleCreatePlaylist}
                    disabled={actionLoading}
                  >
                    Create Spotify Playlist ({selectedSpotifyUris.length})
                  </button>
                )}
              </div>
            </>
          )}
        </div>
      )}

      {scrobbleResult && (
        <div
          role="status"
          style={{
            marginTop: "1rem",
            padding: "0.75rem 1rem",
            border: "1px solid var(--color-border)",
            borderRadius: "4px",
          }}
        >
          {scrobbleResult.message}
        </div>
      )}

      {playlistResult && (
        <div
          role="status"
          style={{
            marginTop: "0.75rem",
            padding: "0.75rem 1rem",
            border: "1px solid var(--color-border)",
            borderRadius: "4px",
          }}
        >
          {playlistResult.message}{" "}
          {playlistResult.playlist_url && (
            <a href={playlistResult.playlist_url} target="_blank" rel="noreferrer">
              Open in Spotify
            </a>
          )}
        </div>
      )}
    </div>
  );
}
