const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || "";

export function cleanSetlistUsername(input) {
  if (!input) return "";
  let cleaned = input.trim();
  if (cleaned.includes("setlist.fm/user/")) {
    cleaned = cleaned.split("setlist.fm/user/").pop();
  } else if (cleaned.includes("setlist.fm/attended/")) {
    cleaned = cleaned.split("setlist.fm/attended/").pop();
  } else if (cleaned.includes("setlist.fm/concerts/")) {
    cleaned = cleaned.split("setlist.fm/concerts/").pop();
  }
  cleaned = cleaned
    .replace(/^\/+|\/+$/g, "")
    .split("/")[0]
    .split("?")[0]
    .trim();
  return cleaned;
}

async function parseResponse(response) {
  if (!response.ok) {
    let detail = "";
    try {
      const parsed = await response.json();
      detail = parsed?.detail || parsed?.message || "";
    } catch {
      detail = await response.text().catch(() => "");
    }
    // Structured details (e.g. the 409 "already_logged" payload) carry their own message
    const detailText = typeof detail === "string" ? detail : detail?.message || "";
    const message = detailText
      ? detailText.startsWith("HTTP")
        ? detailText
        : `HTTP ${response.status}: ${detailText}`
      : `Request failed with HTTP ${response.status}`;
    const error = new Error(message);
    error.status = response.status;
    error.detail = detail;
    throw error;
  }
  if (response.status === 204) return null;
  const contentType = response.headers.get("content-type") || "";
  if (!contentType.includes("application/json")) {
    const text = await response.text().catch(() => "");
    if (text.includes("<!doctype") || text.includes("<html")) {
      throw new Error(
        "Received HTML instead of JSON from server. Please ensure the proxy is properly routing /setlists to the backend."
      );
    }
  }
  return response.json();
}

export async function fetchSetlistStatus({ token }) {
  const response = await fetch(`${API_BASE_URL}/setlists/status`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  return parseResponse(response);
}

export async function searchSetlists({
  token,
  artistName,
  countryCode,
  year,
  month,
  venueName,
  setlistUrlOrId,
  p = 1,
}) {
  const params = new URLSearchParams();
  if (setlistUrlOrId) params.set("setlist_url_or_id", setlistUrlOrId);
  if (artistName) params.set("artist_name", artistName);
  if (countryCode) params.set("country_code", countryCode);
  if (year) params.set("year", year);
  if (month) params.set("month", month);
  if (venueName) params.set("venue_name", venueName);
  if (p) params.set("p", p);

  const response = await fetch(`${API_BASE_URL}/setlists/search?${params.toString()}`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  return parseResponse(response);
}

export async function logManualConcert({
  token,
  artistName,
  venueName,
  city,
  country = "United Kingdom",
  eventDate,
  notes = null,
  setlistUrl = null,
  isFestival = false,
  festivalName = null,
  isCoverBand = false,
  isSupportAct = false,
  ticketPrice = undefined,
  allowDuplicate = false,
}) {
  const response = await fetch(`${API_BASE_URL}/setlists/manual`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify({
      artist_name: artistName,
      venue_name: venueName,
      city,
      country,
      event_date: eventDate,
      ...(notes !== null ? { notes } : {}),
      ...(setlistUrl ? { setlist_url: setlistUrl } : {}),
      is_festival: isFestival,
      festival_name: festivalName,
      is_cover_band: isCoverBand,
      is_support_act: isSupportAct,
      ...(ticketPrice !== undefined ? { ticket_price: ticketPrice } : {}),
      allow_duplicate: allowDuplicate,
    }),
  });
  return parseResponse(response);
}

/** The existing-gig details from a 409 "already logged" response, or null for other errors. */
export function alreadyLoggedInfo(err) {
  return err?.status === 409 && err?.detail?.code === "already_logged" ? err.detail : null;
}

export async function fetchVenueSupportActs({ token, venueId, eventDate, excludeSetlistId }) {
  const params = new URLSearchParams({ venue_id: venueId, event_date: eventDate });
  if (excludeSetlistId) params.set("exclude_setlist_id", excludeSetlistId);

  const response = await fetch(`${API_BASE_URL}/setlists/venue-support?${params.toString()}`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  return parseResponse(response);
}

export async function logConcertAttendance({
  token,
  setlistId,
  supportSetlistIds = [],
  notes = null,
  allowDuplicate = false,
}) {
  const response = await fetch(`${API_BASE_URL}/setlists/attend`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify({
      setlist_id: setlistId,
      support_setlist_ids: supportSetlistIds,
      ...(notes !== null ? { notes } : {}),
      allow_duplicate: allowDuplicate,
    }),
  });
  return parseResponse(response);
}

export async function updateConcert({
  token,
  concertId,
  artistName,
  venueName,
  city = "",
  country = "",
  eventDate,
  tourName = null,
  isFestival = null,
  festivalName = null,
  isCoverBand = null,
  isSupportAct = null,
  ticketPrice = undefined,
  allowDuplicate = false,
}) {
  const response = await fetch(`${API_BASE_URL}/setlists/${concertId}`, {
    method: "PATCH",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify({
      artist_name: artistName,
      venue_name: venueName,
      city,
      country,
      event_date: eventDate,
      tour_name: tourName,
      is_festival: isFestival,
      festival_name: festivalName,
      ...(isCoverBand !== null ? { is_cover_band: isCoverBand } : {}),
      ...(isSupportAct !== null ? { is_support_act: isSupportAct } : {}),
      ...(ticketPrice !== undefined ? { ticket_price: ticketPrice } : {}),
      allow_duplicate: allowDuplicate,
    }),
  });
  return parseResponse(response);
}

export async function updateConcertNotes({ token, concertId, notes }) {
  const response = await fetch(`${API_BASE_URL}/setlists/${concertId}/notes`, {
    method: "PATCH",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify({ notes }),
  });
  return parseResponse(response);
}

export async function fetchSetlistDetail({ token, setlistId }) {
  const response = await fetch(`${API_BASE_URL}/setlists/setlist/${setlistId}`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  return parseResponse(response);
}

/** Query string for viewing a followed person's gigs ("" for your own). */
function viewingQuery(userId, prefix = "?") {
  return userId ? `${prefix}user_id=${encodeURIComponent(userId)}` : "";
}

// My Gigs pages through the list in the browser, so ask for every gig by default
export async function fetchAttendances({ token, limit = 2000, offset = 0, userId }) {
  const params = new URLSearchParams({ limit, offset });
  if (userId) params.set("user_id", userId);
  const response = await fetch(`${API_BASE_URL}/setlists/attendances?${params.toString()}`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  return parseResponse(response);
}

export async function fetchAttendance({ token, concertId, userId }) {
  const response = await fetch(
    `${API_BASE_URL}/setlists/attendances/${concertId}${viewingQuery(userId)}`,
    {
      headers: { Authorization: `Bearer ${token}` },
    }
  );
  return parseResponse(response);
}

export async function fetchGigBill({ token, concertId, userId }) {
  const response = await fetch(
    `${API_BASE_URL}/setlists/attendances/${concertId}/bill${viewingQuery(userId)}`,
    {
      headers: { Authorization: `Bearer ${token}` },
    }
  );
  return parseResponse(response);
}

export async function logBillAct({ token, concertId, setlistId }) {
  const response = await fetch(`${API_BASE_URL}/setlists/attendances/${concertId}/bill`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify({ setlist_id: setlistId }),
  });
  return parseResponse(response);
}

export async function deleteAttendance({ token, concertId, includeSupportActs = true }) {
  const params = new URLSearchParams({ include_support_acts: includeSupportActs });
  const response = await fetch(`${API_BASE_URL}/setlists/${concertId}?${params.toString()}`, {
    method: "DELETE",
    headers: { Authorization: `Bearer ${token}` },
  });
  return parseResponse(response);
}

export async function refreshConcertSetlist({ token, concertId }) {
  const response = await fetch(`${API_BASE_URL}/setlists/${concertId}/refresh`, {
    method: "POST",
    headers: { Authorization: `Bearer ${token}` },
  });
  return parseResponse(response);
}

function reportQuery({ userId, year, limit } = {}) {
  const params = new URLSearchParams();
  if (userId) params.set("user_id", userId);
  if (limit !== undefined && limit !== null) params.set("limit", String(limit));
  if (year && year !== "all") params.set("year", String(year));
  const qs = params.toString();
  return qs ? `?${qs}` : "";
}

export async function fetchArtistsSeenLeaderboard({ token, userId, year }) {
  const response = await fetch(
    `${API_BASE_URL}/setlists/stats/artists${reportQuery({ userId, year })}`,
    {
      headers: { Authorization: `Bearer ${token}` },
    }
  );
  return parseResponse(response);
}

export async function fetchSongsHeardLeaderboard({ token, limit = 1000, userId, year }) {
  const response = await fetch(
    `${API_BASE_URL}/setlists/stats/songs${reportQuery({ userId, limit, year })}`,
    {
      headers: { Authorization: `Bearer ${token}` },
    }
  );
  return parseResponse(response);
}

export async function fetchVenuesVisitedLeaderboard({ token, userId }) {
  const response = await fetch(`${API_BASE_URL}/setlists/stats/venues${viewingQuery(userId)}`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  return parseResponse(response);
}

/** Gig reports (the Gigs tab on Reports). Each one follows the viewed user like the other stats. */
export async function fetchGigsByPeriod({ token, userId, year }) {
  const response = await fetch(
    `${API_BASE_URL}/setlists/stats/gigs-by-period${reportQuery({ userId, year })}`,
    {
      headers: { Authorization: `Bearer ${token}` },
    }
  );
  return parseResponse(response);
}

export async function fetchLiveGap({ token, userId, year }) {
  const response = await fetch(
    `${API_BASE_URL}/setlists/stats/live-gap${reportQuery({ userId, year })}`,
    {
      headers: { Authorization: `Bearer ${token}` },
    }
  );
  return parseResponse(response);
}

/** Your five headline gigs furthest from your home city. Only your own gigs, never a followed person's. */
export async function fetchFurthestGigs({ token, year }) {
  const response = await fetch(
    `${API_BASE_URL}/setlists/stats/furthest-gigs${reportQuery({ year })}`,
    {
      headers: { Authorization: `Bearer ${token}` },
    }
  );
  return parseResponse(response);
}

export async function fetchGigBump({ token, userId, year }) {
  const response = await fetch(
    `${API_BASE_URL}/setlists/stats/gig-bump${reportQuery({ userId, year })}`,
    {
      headers: { Authorization: `Bearer ${token}` },
    }
  );
  return parseResponse(response);
}

/** "I was there too": copies a followed person's gig (and its support acts) to your gigs. */
export async function addFriendsGig({ token, concertId, userId }) {
  const response = await fetch(
    `${API_BASE_URL}/setlists/attendances/${concertId}/add-to-mine${viewingQuery(userId)}`,
    { method: "POST", headers: { Authorization: `Bearer ${token}` } }
  );
  return parseResponse(response);
}

export async function previewSetlistsImport({ token, username, page = 1 }) {
  const cleanedUsername = cleanSetlistUsername(username);
  const params = new URLSearchParams({ username: cleanedUsername, page });
  const response = await fetch(`${API_BASE_URL}/setlists/import/preview?${params.toString()}`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  return parseResponse(response);
}

/** Every show on a profile as a file. Importing that file later uses no Setlist.fm calls. */
export async function downloadProfileExport({ token, username }) {
  const params = new URLSearchParams({ username: cleanSetlistUsername(username) });
  const response = await fetch(
    `${API_BASE_URL}/setlists/import/profile-export?${params.toString()}`,
    {
      headers: { Authorization: `Bearer ${token}` },
    }
  );
  if (!response.ok) await parseResponse(response);
  return response.blob();
}

export async function fetchImportJob({ token }) {
  const response = await fetch(`${API_BASE_URL}/setlists/import/job`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  return parseResponse(response);
}

export async function cancelImportJob({ token }) {
  const response = await fetch(`${API_BASE_URL}/setlists/import/job`, {
    method: "DELETE",
    headers: { Authorization: `Bearer ${token}` },
  });
  return parseResponse(response);
}

export async function importSetlistsFromFile({ token, format, content, updateExisting = false }) {
  const response = await fetch(`${API_BASE_URL}/setlists/import/file`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify({ format, content, update_existing: updateExisting }),
  });
  return parseResponse(response);
}

export async function importSetlistHistory({ token, username, setlistIds = null }) {
  const cleanedUsername = cleanSetlistUsername(username);
  const response = await fetch(`${API_BASE_URL}/setlists/import`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify({
      username: cleanedUsername,
      ...(setlistIds ? { setlist_ids: setlistIds } : {}),
    }),
  });
  return parseResponse(response);
}

export async function fetchGigCompanions({ token, concertId }) {
  const response = await fetch(`${API_BASE_URL}/setlists/attendances/${concertId}/companions`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  return parseResponse(response);
}

export async function addGigCompanions({ token, concertId, friendIds }) {
  const response = await fetch(`${API_BASE_URL}/setlists/attendances/${concertId}/companions`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify({ friend_ids: friendIds }),
  });
  return parseResponse(response);
}

export async function removeGigCompanion({ token, concertId, friendId }) {
  const response = await fetch(
    `${API_BASE_URL}/setlists/attendances/${concertId}/companions/${friendId}`,
    { method: "DELETE", headers: { Authorization: `Bearer ${token}` } }
  );
  return parseResponse(response);
}

export async function fetchGigInvites({ token }) {
  const response = await fetch(`${API_BASE_URL}/setlists/invites`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  return parseResponse(response);
}

export async function answerGigInvite({ token, inviteId, add }) {
  const response = await fetch(
    `${API_BASE_URL}/setlists/invites/${inviteId}/${add ? "add" : "dismiss"}`,
    { method: "POST", headers: { Authorization: `Bearer ${token}` } }
  );
  return parseResponse(response);
}

export async function fetchGigTravelAndVenues({ token, userId = null, year = null }) {
  const response = await fetch(
    `${API_BASE_URL}/setlists/stats/travel-and-venues${reportQuery({ userId, year })}`,
    {
      headers: { Authorization: `Bearer ${token}` },
    }
  );
  return parseResponse(response);
}

export async function fetchGigBadges({ token, userId = null, year = null }) {
  const response = await fetch(
    `${API_BASE_URL}/setlists/stats/badges${reportQuery({ userId, year })}`,
    {
      headers: { Authorization: `Bearer ${token}` },
    }
  );
  return parseResponse(response);
}

export async function fetchLiveFirstDiscoveries({ token, userId = null, limit = 20 }) {
  const params = new URLSearchParams();
  if (userId) params.set("user_id", userId);
  if (limit) params.set("limit", limit);
  const qs = params.toString() ? `?${params.toString()}` : "";
  const response = await fetch(`${API_BASE_URL}/setlists/stats/live-first${qs}`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  return parseResponse(response);
}

export async function fetchGigSurgeLeaderboard({ token, userId = null, limit = 5, year = null }) {
  const response = await fetch(
    `${API_BASE_URL}/setlists/stats/surge-leaderboard${reportQuery({ userId, limit, year })}`,
    {
      headers: { Authorization: `Bearer ${token}` },
    }
  );
  return parseResponse(response);
}

export async function fetchGigDayOfWeek({ token, userId = null, year = null }) {
  const response = await fetch(
    `${API_BASE_URL}/setlists/stats/day-of-week${reportQuery({ userId, year })}`,
    {
      headers: { Authorization: `Bearer ${token}` },
    }
  );
  return parseResponse(response);
}

export async function fetchGigMapPins({ token, userId = null, year = null }) {
  const response = await fetch(
    `${API_BASE_URL}/setlists/stats/map-pins${reportQuery({ userId, year })}`,
    {
      headers: { Authorization: `Bearer ${token}` },
    }
  );
  return parseResponse(response);
}

export async function fetchGigCadenceMatrix({ token, userId = null, year = null }) {
  const response = await fetch(
    `${API_BASE_URL}/setlists/stats/cadence-matrix${reportQuery({ userId, year })}`,
    {
      headers: { Authorization: `Bearer ${token}` },
    }
  );
  return parseResponse(response);
}

export async function fetchDiscoveredGigs({
  token,
  scope,
  onlyMyArtists,
  radiusMiles,
  dateWindow,
  country,
  cities,
  onlyNew,
  onlyInterested,
  scale,
  includeOpenMic,
  includeCovers,
  includeClassical,
  includeTributes,
  q,
}) {
  const params = new URLSearchParams();
  if (q && String(q).trim()) params.set("q", String(q).trim());
  if (scope) params.set("scope", scope);
  if (onlyMyArtists !== undefined && onlyMyArtists !== null) {
    params.set("only_my_artists", String(onlyMyArtists));
  }
  if (radiusMiles !== undefined && radiusMiles !== null) {
    params.set("radius_miles", String(radiusMiles));
  }
  if (dateWindow) params.set("date_window", dateWindow);
  if (country !== undefined && country !== null) params.set("country", country);
  if (cities !== undefined && cities !== null) {
    params.set("cities", Array.isArray(cities) ? cities.join(",") : String(cities));
  }
  if (onlyNew !== undefined && onlyNew !== null) params.set("only_new", String(onlyNew));
  if (onlyInterested !== undefined && onlyInterested !== null) {
    params.set("only_interested", String(onlyInterested));
  }
  if (scale) params.set("scale", scale);
  if (includeOpenMic !== undefined && includeOpenMic !== null) {
    params.set("include_open_mic", String(includeOpenMic));
  }
  if (includeCovers !== undefined && includeCovers !== null) {
    params.set("include_covers", String(includeCovers));
  }
  if (includeClassical !== undefined && includeClassical !== null) {
    params.set("include_classical", String(includeClassical));
  }
  if (includeTributes !== undefined && includeTributes !== null) {
    params.set("include_tributes", String(includeTributes));
  }
  const qs = params.toString() ? `?${params.toString()}` : "";
  const response = await fetch(`${API_BASE_URL}/setlists/discover${qs}`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  return parseResponse(response);
}

export async function toggleDiscoveredGigInterest({ token, gigId, interested }) {
  const response = await fetch(`${API_BASE_URL}/setlists/discover/${gigId}/interest`, {
    method: interested ? "POST" : "DELETE",
    headers: { Authorization: `Bearer ${token}` },
  });
  return parseResponse(response);
}

export async function attendDiscoveredGig({ token, gigId }) {
  const response = await fetch(`${API_BASE_URL}/setlists/discover/${gigId}/attend`, {
    method: "POST",
    headers: { Authorization: `Bearer ${token}` },
  });
  return parseResponse(response);
}

export async function saveGigDiscoverySettings({
  token,
  localGigRadiusMiles,
  gigDiscoveryFilters,
}) {
  const body = {};
  if (localGigRadiusMiles !== undefined) body.local_gig_radius_miles = localGigRadiusMiles;
  if (gigDiscoveryFilters !== undefined) body.gig_discovery_filters = gigDiscoveryFilters;
  const response = await fetch(`${API_BASE_URL}/users/me/settings/gig-discovery`, {
    method: "PATCH",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify(body),
  });
  return parseResponse(response);
}


export async function fetchVenueGigsForReport({ token, venueName, year, userId }) {
  const params = new URLSearchParams({ venue_name: venueName });
  if (year && year !== "all") params.set("year", String(year));
  if (userId) params.set("user_id", String(userId));
  const response = await fetch(`${API_BASE_URL}/setlists/reports/venue-gigs?${params.toString()}`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  return parseResponse(response);
}

export async function fetchGigCostsReport({ token, year, userId }) {
  const params = new URLSearchParams();
  if (year && year !== "all") params.set("year", String(year));
  if (userId) params.set("user_id", String(userId));
  const qs = params.toString();
  const response = await fetch(`${API_BASE_URL}/setlists/reports/costs${qs ? `?${qs}` : ""}`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  return parseResponse(response);
}
