import React from "react";

// Links and cover art come from another user, so only trust plain https values.
export function parseHttps(value) {
  try {
    const url = new URL(value);
    return url.protocol === "https:" ? url : null;
  } catch {
    return null;
  }
}

export function safeSpotifyUrl(value) {
  const url = parseHttps(value);
  return url && url.hostname === "open.spotify.com" ? url.href : null;
}

export function buildSpotifyUrl(rec) {
  const direct = safeSpotifyUrl(rec.spotify_url);
  if (direct) return direct;
  if (rec.spotify_uri) {
    const parts = rec.spotify_uri.split(":");
    const spotifyId = parts.pop();
    const type =
      parts.pop() ||
      (rec.item_type === "album" ? "album" : rec.item_type === "artist" ? "artist" : "track");
    return `https://open.spotify.com/${type}/${spotifyId}`;
  }
  const query =
    rec.item_type === "artist"
      ? rec.artist_name || rec.title
      : `${rec.artist_name || ""} ${rec.title}`.trim();
  return `https://open.spotify.com/search/${encodeURIComponent(query)}`;
}

export function metaOf(rec) {
  if (rec.item_type === "artist") return "Artist";
  const kind = rec.item_type === "album" ? "Album" : "Song";
  const base = rec.artist_name ? `${kind} by ${rec.artist_name}` : kind;
  const album = rec.album_name && rec.album_name !== rec.title ? ` · ${rec.album_name}` : "";
  return rec.item_type === "album" ? base : `${base}${album}`;
}

export function ThumbUpIcon() {
  return (
    <svg
      width="16"
      height="16"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M7 10v12" />
      <path d="M15 5.88 14 10h5.83a2 2 0 0 1 1.92 2.56l-2.33 8A2 2 0 0 1 17.5 22H4a2 2 0 0 1-2-2v-8a2 2 0 0 1 2-2h2.76a2 2 0 0 0 1.79-1.11L12 2a3.13 3.13 0 0 1 3 3.88Z" />
    </svg>
  );
}

export function ThumbDownIcon() {
  return (
    <svg
      width="16"
      height="16"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M17 14V2" />
      <path d="M9 18.12 10 14H4.17a2 2 0 0 1-1.92-2.56l2.33-8A2 2 0 0 1 6.5 2H20a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-2.76a2 2 0 0 0-1.79 1.11L12 22a3.13 3.13 0 0 1-3-3.88Z" />
    </svg>
  );
}
