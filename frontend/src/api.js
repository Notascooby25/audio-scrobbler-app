import { toQueryParams } from "./dateRange";

export const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || "";

async function parseResponse(response) {
  if (!response.ok) {
    let detail = "";
    if (typeof response.text === "function") {
      const text = await response.text().catch(() => "");
      try {
        const parsed = JSON.parse(text);
        detail = parsed?.detail || parsed?.message || "";
      } catch {
        detail = text.slice(0, 300);
      }
    } else if (typeof response.json === "function") {
      const body = await response.json().catch(() => null);
      detail = body?.detail || body?.message || "";
    }
    const message = detail
      ? `HTTP ${response.status}: ${detail}`
      : `Request failed with HTTP ${response.status} (${response.statusText || "Error"})`;
    const error = new Error(message);
    error.status = response.status;
    error.detail = detail;
    throw error;
  }
  return response.json();
}

export async function requestDevelopmentToken(userId) {
  const response = await fetch(`${API_BASE_URL}/auth/dev-token`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ user_id: Number(userId) }),
  });
  return parseResponse(response);
}

export async function requestSpotifyAuthorization(forceDialog = false) {
  const params = forceDialog ? "?force_dialog=true" : "";
  const response = await fetch(`${API_BASE_URL}/auth/spotify/authorize${params}`);
  return parseResponse(response);
}

export async function fetchSpotifyStatus() {
  const response = await fetch(`${API_BASE_URL}/auth/spotify/status`);
  return parseResponse(response);
}

export function redirectToAuthorization(url) {
  window.location.assign(url);
}

export async function fetchMonthlySummary({ token, fromMonth, toMonth }) {
  const params = new URLSearchParams();
  if (fromMonth) params.set("from_month", fromMonth);
  if (toMonth) params.set("to_month", toMonth);

  const query = params.toString();
  const response = await fetch(
    `${API_BASE_URL}/analytics/monthly-summary${query ? `?${query}` : ""}`,
    {
      headers: { Authorization: `Bearer ${token}` },
    }
  );
  return parseResponse(response);
}

export async function fetchRecentScrobbles({ token, limit, offset }) {
  const params = new URLSearchParams();
  if (limit) params.set("limit", limit);
  if (offset) params.set("offset", offset);

  const query = params.toString();
  const response = await fetch(
    `${API_BASE_URL}/analytics/recent-scrobbles${query ? `?${query}` : ""}`,
    {
      headers: { Authorization: `Bearer ${token}` },
    }
  );
  return parseResponse(response);
}

export async function submitImportScrobbles({ token, source, entries }) {
  if (!token) {
    const noTokenErr = new Error(
      "You are not signed in. Please sign in with a Development User ID (e.g. 1) before importing."
    );
    noTokenErr.status = 401;
    throw noTokenErr;
  }
  try {
    const response = await fetch(`${API_BASE_URL}/import/scrobbles`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${token}`,
      },
      body: JSON.stringify({ source, entries }),
    });
    return await parseResponse(response);
  } catch (error) {
    if (error instanceof TypeError) {
      throw new Error(
        `Network failure (fetch failed): Unable to reach the backend at "${API_BASE_URL || window.location.origin}". Ensure the backend container is running and healthy. Details: ${error.message}`
      );
    }
    throw error;
  }
}

export async function submitUnifiedImport({ token, entries, source, onProgress }) {
  if (!token) {
    const noTokenErr = new Error(
      "You are not signed in. Please sign in with a Development User ID (e.g. 1) before importing."
    );
    noTokenErr.status = 401;
    throw noTokenErr;
  }
  try {
    const response = await fetch(`${API_BASE_URL}/import/unified?stream=true`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${token}`,
      },
      body: JSON.stringify({ entries, source: source || null }),
    });

    if (!response.ok) {
      return await parseResponse(response);
    }

    if (!response.body || typeof response.body.getReader !== "function") {
      return await response.json();
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let finalResult = null;

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split("\n\n");
      buffer = lines.pop() || "";

      for (const block of lines) {
        if (!block.trim()) continue;
        const eventMatch = block.match(/^event:\s*(\w+)/m);
        const dataMatch = block.match(/^data:\s*(.+)$/m);
        if (dataMatch) {
          try {
            const parsedData = JSON.parse(dataMatch[1]);
            if (onProgress && typeof onProgress === "function") {
              onProgress(parsedData);
            }
            if ((eventMatch && eventMatch[1] === "complete") || parsedData.stage === "completion") {
              finalResult = parsedData;
            }
          } catch {
            // Ignore parse errors on partial chunks
          }
        }
      }
    }

    if (!finalResult) {
      finalResult = {
        status: "ok",
        source: source || "auto",
        summary: { inserted: entries.length, skipped: 0, duplicate: 0 },
      };
    }
    return finalResult;
  } catch (error) {
    if (error instanceof TypeError) {
      throw new Error(
        `Network failure (fetch failed): Unable to reach the backend at "${API_BASE_URL || window.location.origin}". Ensure the backend container is running and healthy. Details: ${error.message}`
      );
    }
    throw error;
  }
}

export function fetchCachedArtwork({ trackId, token }) {
  const headers = token ? { Authorization: `Bearer ${token}` } : {};
  return fetch(`${API_BASE_URL}/artwork/cache/${encodeURIComponent(trackId)}`, { headers }).then(parseResponse);
}

export async function startArtworkBackfill({ token, onProgress, signal }) {
  if (!token) {
    const noTokenErr = new Error(
      "You are not signed in. Please sign in with a Development User ID (e.g. 1) before importing."
    );
    noTokenErr.status = 401;
    throw noTokenErr;
  }
  try {
    const response = await fetch(`${API_BASE_URL}/artwork/backfill`, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${token}`,
      },
      signal,
    });

    if (!response.ok) {
      return await parseResponse(response);
    }

    if (!response.body || typeof response.body.getReader !== "function") {
      return await response.json();
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let finalResult = null;

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split("\n\n");
      buffer = lines.pop() || "";

      for (const block of lines) {
        if (!block.trim()) continue;
        const eventMatch = block.match(/^event:\s*(\w+)/m);
        const dataMatch = block.match(/^data:\s*(.+)$/m);
        if (dataMatch) {
          try {
            const parsedData = JSON.parse(dataMatch[1]);
            if (onProgress && typeof onProgress === "function") {
              onProgress(parsedData);
            }
            if ((eventMatch && eventMatch[1] === "complete") || parsedData.stage === "completion") {
              finalResult = parsedData;
            }
          } catch {
            // Ignore parse errors on partial chunks
          }
        }
      }
    }

    return finalResult || { status: "ok", summary: { inserted: 0, skipped: 0, duplicate: 0 } };
  } catch (error) {
    if (error instanceof TypeError) {
      throw new Error(
        `Network failure (fetch failed): Unable to reach the backend at "${API_BASE_URL || window.location.origin}". Ensure the backend container is running and healthy. Details: ${error.message}`
      );
    }
    throw error;
  }
}

export function deleteImportedScrobbles({ token, source }) {
  return fetchAnalyticsResource(`/import/scrobbles/${encodeURIComponent(source)}`, {
    token,
    method: "DELETE",
  });
}

export async function followUser({ token, userId }) {
  const response = await fetch(`${API_BASE_URL}/users/${userId}/follow`, {
    method: "POST",
    headers: { Authorization: `Bearer ${token}` },
  });
  return parseResponse(response);
}

export async function unfollowUser({ token, userId }) {
  const response = await fetch(`${API_BASE_URL}/users/${userId}/follow`, {
    method: "DELETE",
    headers: { Authorization: `Bearer ${token}` },
  });
  return parseResponse(response);
}

export async function searchUsers({ token, query }) {
  const params = new URLSearchParams({ q: query });
  const response = await fetch(`${API_BASE_URL}/users/search?${params.toString()}`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  return parseResponse(response);
}

export async function fetchUserProfile({ token, userId }) {
  const response = await fetch(`${API_BASE_URL}/users/${userId}/profile`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  return parseResponse(response);
}

export async function fetchNowPlaying({ token, userId }) {
  const response = await fetch(`${API_BASE_URL}/users/${userId}/now-playing`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  return parseResponse(response);
}

export async function fetchUserCharts({ token, userId, entity, range, limit }) {
  const params = new URLSearchParams();
  if (entity) params.set("entity", entity);
  if (range) params.set("range", range);
  if (limit) params.set("limit", limit);

  const query = params.toString();
  const response = await fetch(
    `${API_BASE_URL}/analytics/charts/${userId}${query ? `?${query}` : ""}`,
    {
      headers: { Authorization: `Bearer ${token}` },
    }
  );
  return parseResponse(response);
}

async function fetchAnalyticsResource(path, { token, method = "GET", params = {}, body } = {}) {
  const query = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== "") query.set(key, value);
  });
  const suffix = query.toString() ? `?${query.toString()}` : "";
  const response = await fetch(`${API_BASE_URL}${path}${suffix}`, {
    method,
    headers: {
      Authorization: `Bearer ${token}`,
      ...(body ? { "Content-Type": "application/json" } : {}),
    },
    ...(body ? { body: JSON.stringify(body) } : {}),
  });
  return parseResponse(response);
}

export function fetchStatsSummary({ token }) {
  return fetchAnalyticsResource("/stats/summary", { token });
}

export function fetchStatsChart({ token, entity, limit, dateRange }) {
  const params = { limit, ...(dateRange ? toQueryParams(dateRange) : {}) };
  return fetchAnalyticsResource(`/stats/top-${entity}`, { token, params });
}

export function fetchLibraryCollection({
  token,
  entity,
  limit,
  offset,
  dateRange,
  search,
  userId,
}) {
  const params = {
    limit,
    offset,
    search,
    user_id: userId,
    ...(dateRange ? toQueryParams(dateRange) : {}),
  };
  return fetchAnalyticsResource(`/library/${entity}`, { token, params });
}

export function fetchLibraryScrobbles({
  token,
  limit,
  offset,
  dateRange,
  filterEntity,
  filterName,
  filterSecondary,
  search,
  userId,
}) {
  return fetchAnalyticsResource("/library/scrobbles", {
    token,
    params: {
      limit,
      offset,
      filter_entity: filterEntity,
      filter_name: filterName,
      filter_secondary: filterSecondary,
      search,
      user_id: userId,
      ...(dateRange ? toQueryParams(dateRange) : {}),
    },
  });
}

export function fetchLibraryTimeline({ token, userId }) {
  return fetchAnalyticsResource("/library/timeline", { token, params: { user_id: userId } });
}

export function fetchReportsSummary({ token, dateRange, userId }) {
  const params = { user_id: userId, ...(dateRange ? toQueryParams(dateRange) : {}) };
  return fetchAnalyticsResource("/reports/summary", { token, params });
}

export function fetchReportsCharts({ token, dateRange, userId }) {
  const params = { user_id: userId, ...(dateRange ? toQueryParams(dateRange) : {}) };
  return fetchAnalyticsResource("/reports/charts", { token, params });
}

export function fetchReportsEntity({ token, entity, dateRange, userId }) {
  const params = { user_id: userId, ...(dateRange ? toQueryParams(dateRange) : {}) };
  return fetchAnalyticsResource(`/reports/${entity}`, { token, params });
}

export function fetchFriendsComparison({ token, dateRange }) {
  const params = dateRange ? toQueryParams(dateRange) : {};
  return fetchAnalyticsResource("/reports/friends-comparison", { token, params });
}

export function fetchUserSettings({ token }) {
  return fetchAnalyticsResource("/users/me/settings", { token });
}

export function updateUserSettings({ token, changes }) {
  return fetchAnalyticsResource("/users/me/settings", { token, method: "PATCH", body: changes });
}

/** Looks the city up on the map and stores it as your home for gig distances. */
export function setHomeCity({ token, city }) {
  return fetchAnalyticsResource("/users/me/settings/home-city", {
    token,
    method: "PUT",
    body: { city },
  });
}

export function clearHomeCity({ token }) {
  return fetchAnalyticsResource("/users/me/settings/home-city", { token, method: "DELETE" });
}

export function fetchScrobbleSettings({ token }) {
  return fetchAnalyticsResource("/users/me/settings/scrobble", { token });
}

export function updateScrobbleSettings({ token, changes }) {
  return fetchAnalyticsResource("/users/me/settings/scrobble", {
    token,
    method: "PATCH",
    body: changes,
  });
}

export function enableLikedTracksSync({ token }) {
  return fetchAnalyticsResource("/spotify/sync-liked", { token, method: "POST" });
}

export function likeTrack({ token, trackId, payload = {} }) {
  return fetchAnalyticsResource(`/spotify/like-track/${encodeURIComponent(trackId)}`, {
    token,
    method: "PUT",
    body: payload,
  });
}

export function unlikeTrack({ token, trackId }) {
  return fetchAnalyticsResource(`/spotify/like-track/${encodeURIComponent(trackId)}`, {
    token,
    method: "DELETE",
  });
}

export function likeAlbum({ token, albumId, payload = {} }) {
  return fetchAnalyticsResource(`/spotify/like-album/${encodeURIComponent(albumId)}`, {
    token,
    method: "PUT",
    body: payload,
  });
}

export function unlikeAlbum({ token, albumId }) {
  return fetchAnalyticsResource(`/spotify/like-album/${encodeURIComponent(albumId)}`, {
    token,
    method: "DELETE",
  });
}

export function fetchFollowing({ token }) {
  return fetchAnalyticsResource("/users/me/following", { token });
}

export function fetchFollowers({ token }) {
  return fetchAnalyticsResource("/users/me/followers", { token });
}

export async function removeFollower({ token, userId }) {
  const response = await fetch(`${API_BASE_URL}/users/me/followers/${userId}`, {
    method: "DELETE",
    headers: { Authorization: `Bearer ${token}` },
  });
  return parseResponse(response);
}

export function fetchLeaderboard({ token, dateRange }) {
  const params = dateRange ? toQueryParams(dateRange) : {};
  return fetchAnalyticsResource("/users/me/leaderboard", { token, params });
}

export function fetchBlocks({ token }) {
  return fetchAnalyticsResource("/users/me/blocks", { token });
}

export function createBlock({ token, entityType, name }) {
  return fetchAnalyticsResource("/users/me/blocks", {
    token,
    method: "POST",
    body: { entity_type: entityType, name },
  });
}

export async function removeBlock({ token, blockId }) {
  const response = await fetch(`${API_BASE_URL}/users/me/blocks/${blockId}`, {
    method: "DELETE",
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!response.ok) throw new Error(`Request failed (${response.status})`);
}

export function deleteLibraryEntries({ token, entityType, name, secondary }) {
  return fetchAnalyticsResource("/library/delete-entries", {
    token,
    method: "POST",
    body: { entity_type: entityType, name, secondary },
  });
}

export function clearLibraryArtwork({ token, entityType, name, secondary }) {
  return fetchAnalyticsResource("/library/clear-artwork", {
    token,
    method: "POST",
    body: { entity_type: entityType, name, secondary },
  });
}

export function deleteLibraryScrobbles({ token, ids }) {
  return fetchAnalyticsResource("/library/delete-scrobbles", {
    token,
    method: "POST",
    body: { ids },
  });
}
export function fetchImportBatches({ token }) {
  return fetchAnalyticsResource("/import/batches", { token });
}

export function advancedDeleteImports({ token, source, startDate, endDate, batchTime }) {
  return fetchAnalyticsResource("/import/advanced-delete", {
    token,
    method: "POST",
    body: {
      source: source || null,
      start_date: startDate || null,
      end_date: endDate || null,
      batch_time: batchTime || null,
    },
  });
}

export async function downloadScrobblesExport({ token, format = "csv" }) {
  const response = await fetch(
    `${API_BASE_URL}/import/export?format=${encodeURIComponent(format)}`,
    {
      headers: { Authorization: `Bearer ${token}` },
    }
  );
  if (!response.ok) {
    throw new Error(`Export failed with HTTP ${response.status}`);
  }
  const blob = await response.blob();
  const contentDisposition = response.headers.get("content-disposition") || "";
  let filename = `audio-scrobbler-history.${format}`;
  const match = contentDisposition.match(/filename="?([^";]+)"?/);
  if (match && match[1]) {
    filename = match[1];
  }
  const url = window.URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  window.URL.revokeObjectURL(url);
}

export function copyScrobbles({ token, userId, startDate, endDate }) {
  return fetchAnalyticsResource(`/users/${userId}/copy-scrobbles`, {
    token,
    method: "POST",
    body: {
      start_date: startDate,
      end_date: endDate,
    },
  });
}

export function shareScrobbles({ token, userId, startDate, endDate }) {
  return fetchAnalyticsResource(`/users/${userId}/share-scrobbles`, {
    token,
    method: "POST",
    body: {
      start_date: startDate,
      end_date: endDate,
    },
  });
}

export async function fetchNotifications({ token }) {
  const res = await fetch(`${API_BASE_URL}/notifications`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!res.ok) throw new Error("Failed to fetch notifications");
  return res.json();
}

export async function fetchUnreadNotificationCount({ token }) {
  const res = await fetch(`${API_BASE_URL}/notifications/unread_count`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!res.ok) throw new Error("Failed to fetch unread count");
  return res.json();
}

export async function markNotificationsRead({ token }) {
  const res = await fetch(`${API_BASE_URL}/notifications/mark_read`, {
    method: "POST",
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!res.ok) throw new Error("Failed to mark notifications read");
  return res.json();
}

export async function deleteNotification({ token, notificationId }) {
  const res = await fetch(`${API_BASE_URL}/notifications/${notificationId}`, {
    method: "DELETE",
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!res.ok) throw new Error("Failed to delete notification");
  return res.json();
}

export async function clearNotifications({ token, readOnly = true }) {
  const res = await fetch(`${API_BASE_URL}/notifications?read_only=${readOnly}`, {
    method: "DELETE",
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!res.ok) throw new Error("Failed to clear notifications");
  return res.json();
}

export async function sendRecommendation({ token, payload }) {
  const res = await fetch(`${API_BASE_URL}/recommendations`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify(payload),
  });
  return parseResponse(res);
}

export async function fetchActiveRecommendations({ token }) {
  const res = await fetch(`${API_BASE_URL}/recommendations/active`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  return parseResponse(res);
}

export async function updateRecommendationStatus({ token, recommendationId, status }) {
  const res = await fetch(`${API_BASE_URL}/recommendations/${recommendationId}/status`, {
    method: "PATCH",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify({ status }),
  });
  return parseResponse(res);
}

export async function fetchRecommendationHistory({ token, direction = "received" }) {
  const params = new URLSearchParams({ direction });
  const res = await fetch(`${API_BASE_URL}/recommendations/history?${params.toString()}`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  return parseResponse(res);
}

export async function updateRecommendationFeedback({ token, recommendationId, rating, replyNote }) {
  const body = {};
  if (rating !== undefined) body.rating = rating;
  if (replyNote !== undefined) body.reply_note = replyNote;
  const res = await fetch(`${API_BASE_URL}/recommendations/${recommendationId}/feedback`, {
    method: "PATCH",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify(body),
  });
  return parseResponse(res);
}

export async function subscribeToPushNotifications({ token, subscription }) {
  const res = await fetch(`${API_BASE_URL}/notifications/push/subscribe`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify({
      endpoint: subscription.endpoint,
      p256dh: subscription.keys ? subscription.keys.p256dh : "",
      auth: subscription.keys ? subscription.keys.auth : "",
    }),
  });
  if (!res.ok) throw new Error("Failed to subscribe to push notifications");
  return res.json();
}

export async function unsubscribeFromPushNotifications({ token, endpoint }) {
  const res = await fetch(`${API_BASE_URL}/notifications/push/unsubscribe`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify({ endpoint }),
  });
  if (!res.ok) throw new Error("Failed to turn off push notifications");
  return res.json();
}

export async function fetchVapidPublicKey() {
  const res = await fetch(`${API_BASE_URL}/notifications/push/vapid_public_key`);
  if (!res.ok) throw new Error("Failed to fetch VAPID key");
  return res.json();
}

export async function sendTestNotification({ token }) {
  const res = await fetch(`${API_BASE_URL}/notifications/push/test`, {
    method: "POST",
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!res.ok) throw new Error("Failed to send test notification");
  return res.json();
}

export async function fetchRediscoverTracks({ token, mode = "forgotten", limit = 15 }) {
  const params = new URLSearchParams();
  if (mode) params.set("mode", mode);
  if (limit) params.set("limit", String(limit));
  const response = await fetch(`${API_BASE_URL}/analytics/rediscover?${params.toString()}`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  return parseResponse(response);
}

export async function createRediscoverPlaylist({ token, mode = "forgotten", title, trackIds }) {
  const body = { mode };
  if (title) body.title = title;
  if (trackIds && trackIds.length > 0) body.track_ids = trackIds;
  const response = await fetch(`${API_BASE_URL}/analytics/rediscover/playlist`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify(body),
  });
  return parseResponse(response);
}

export async function fetchJukeboxAlbums({ token }) {
  const response = await fetch(`${API_BASE_URL}/jukebox/albums`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  return parseResponse(response);
}

export async function recordJukeboxPick({ token, albumId, mode }) {
  const response = await fetch(`${API_BASE_URL}/jukebox/record-pick`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify({ album_id: albumId, mode }),
  });
  return parseResponse(response);
}

export async function fetch1001Albums({ token }) {
  const response = await fetch(`${API_BASE_URL}/jukebox/1001-albums`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  return parseResponse(response);
}

export async function toggle1001AlbumCompleted({ token, albumId, isCompleted, source = "manual" }) {
  const response = await fetch(`${API_BASE_URL}/jukebox/1001-albums/${albumId}/toggle-completed`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify({ is_completed: isCompleted, source }),
  });
  return parseResponse(response);
}

export async function record1001PendingPlay({ token, albumId }) {
  const response = await fetch(`${API_BASE_URL}/jukebox/1001-albums/pending-play`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify({ album_id: albumId }),
  });
  return parseResponse(response);
}

export async function dismiss1001PendingPlay({ token, albumId = null }) {
  const response = await fetch(`${API_BASE_URL}/jukebox/1001-albums/dismiss-pending`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify(albumId !== null ? { album_id: albumId } : {}),
  });
  return parseResponse(response);
}

export async function fetchRoughTradeAlbums({ token }) {
  const response = await fetch(`${API_BASE_URL}/jukebox/rough-trade-albums`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  return parseResponse(response);
}

export async function toggleRoughTradeAlbumCompleted({
  token,
  albumId,
  isCompleted,
  source = "manual",
}) {
  const response = await fetch(
    `${API_BASE_URL}/jukebox/rough-trade-albums/${albumId}/toggle-completed`,
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${token}`,
      },
      body: JSON.stringify({ is_completed: isCompleted, source }),
    }
  );
  return parseResponse(response);
}

export async function recordRoughTradePendingPlay({ token, albumId }) {
  const response = await fetch(`${API_BASE_URL}/jukebox/rough-trade-albums/pending-play`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify({ album_id: albumId }),
  });
  return parseResponse(response);
}

export async function dismissRoughTradePendingPlay({ token, albumId = null }) {
  const response = await fetch(`${API_BASE_URL}/jukebox/rough-trade-albums/dismiss-pending`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify(albumId !== null ? { album_id: albumId } : {}),
  });
  return parseResponse(response);
}

export async function generateJukeboxShortcutToken({ token }) {
  const response = await fetch(`${API_BASE_URL}/users/me/settings/jukebox-shortcut-token`, {
    method: "POST",
    headers: { Authorization: `Bearer ${token}` },
  });
  return parseResponse(response);
}

export async function revokeJukeboxShortcutToken({ token }) {
  const response = await fetch(`${API_BASE_URL}/users/me/settings/jukebox-shortcut-token`, {
    method: "DELETE",
    headers: { Authorization: `Bearer ${token}` },
  });
  return parseResponse(response);
}

export async function rollAndPlayJukebox({
  token,
  source = null,
  mode = "any",
  spotifyUri = null,
  title = null,
  artist = null,
  artworkUrl = null,
}) {
  const response = await fetch(`${API_BASE_URL}/jukebox/roll-and-play`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify({
      source,
      mode,
      spotify_uri: spotifyUri,
      title,
      artist,
      artwork_url: artworkUrl,
    }),
  });
  return parseResponse(response);
}

export async function fetchFollowingCompatibility({ token }) {
  const response = await fetch(`${API_BASE_URL}/users/following/compatibility`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  return parseResponse(response);
}
