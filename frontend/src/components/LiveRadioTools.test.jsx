import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import LiveRadioTools from "./LiveRadioTools";

vi.mock("../session", () => ({
  readSession: () => ({ accessToken: "test-token" }),
}));

describe("LiveRadioTools", () => {
  beforeEach(() => {
    localStorage.clear();
    vi.restoreAllMocks();
  });

  afterEach(() => {
    cleanup();
  });

  it("renders grouped stations defaulting to Absolute Radio 90s and persists selection", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({
          default_station_slug: "absolute_90s",
          groups: [
            {
              group: "Absolute Radio Network",
              stations: [
                { slug: "absolute_radio", name: "Absolute Radio", is_default: false },
                { slug: "absolute_90s", name: "Absolute Radio 90s", is_default: true },
              ],
            },
            {
              group: "BBC Radio",
              stations: [{ slug: "bbc_6music", name: "BBC Radio 6 Music", is_default: false }],
            },
          ],
        }),
      })
    );

    render(<LiveRadioTools />);
    const select = screen.getByLabelText("Radio Station");
    expect(select.value).toBe("absolute_90s");

    fireEvent.change(select, { target: { value: "bbc_6music" } });
    expect(select.value).toBe("bbc_6music");
    expect(localStorage.getItem("live-radio-last-station")).toBe("bbc_6music");
  });

  it("validates that end time is after start time", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ default_station_slug: "absolute_90s", groups: [] }),
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<LiveRadioTools />);
    fireEvent.change(screen.getByLabelText("From (UK Time)"), { target: { value: "14:00" } });
    fireEvent.change(screen.getByLabelText("To (UK Time)"), { target: { value: "12:00" } });
    fireEvent.click(screen.getByRole("button", { name: "Fetch Tracklist" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "End time must be after start time on the same day."
    );
    expect(fetchMock).not.toHaveBeenCalledWith(
      expect.stringContaining("/tools/live-radio/fetch"),
      expect.anything()
    );
  });

  it("fetches tracks, supports select/deselect all, scrobbles, and exports Spotify playlist", async () => {
    const fetchMock = vi.fn(async (url) => {
      if (String(url).includes("/tools/live-radio/stations")) {
        return {
          ok: true,
          json: async () => ({ default_station_slug: "absolute_90s", groups: [] }),
        };
      }
      if (String(url).includes("/tools/live-radio/fetch")) {
        return {
          ok: true,
          json: async () => ({
            station_slug: "bbc_radio_one_anthems",
            station_name: "BBC Radio 1 Anthems",
            window_start_utc: "2026-12-03T09:00:00Z",
            window_end_utc: "2026-12-03T12:00:00Z",
            warnings: ["Timestamps marked as estimated."],
            tracks: [
              {
                segment_id: "s1",
                artist: "Oasis",
                title: "Wonderwall",
                album: null,
                played_at: "2026-12-03T09:30:00Z",
                duration_seconds: 258,
                artwork_url: null,
                spotify_uri: "spotify:track:111",
                station_slug: "bbc_radio_one_anthems",
                station_name: "BBC Radio 1 Anthems",
                timestamp_estimated: false,
                show_title: "Anthems",
              },
              {
                segment_id: "s2",
                artist: "Royal Blood",
                title: "Ten Over Ten",
                album: null,
                played_at: "2026-12-03T10:00:00Z",
                duration_seconds: null,
                artwork_url: null,
                spotify_uri: null,
                station_slug: "bbc_radio_one_anthems",
                station_name: "BBC Radio 1 Anthems",
                timestamp_estimated: true,
                show_title: "Live Lounge",
              },
            ],
          }),
        };
      }
      if (String(url).includes("/tools/live-radio/scrobble")) {
        return {
          ok: true,
          json: async () => ({
            message: "Scrobbled 1 tracks (0 duplicates skipped).",
            scrobbled_count: 1,
            duplicate_count: 0,
          }),
        };
      }
      if (String(url).includes("/tools/scope-creep/playlist")) {
        return {
          ok: true,
          json: async () => ({
            message: "Created playlist 'BBC Radio 1 Anthems' with 1 tracks.",
            playlist_url: "https://open.spotify.com/playlist/xyz",
          }),
        };
      }
      return { ok: false, json: async () => ({ detail: "Unexpected call" }) };
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<LiveRadioTools />);
    fireEvent.click(screen.getByRole("button", { name: "Fetch Tracklist" }));

    expect(await screen.findByText(/Oasis — Wonderwall/)).toBeInTheDocument();
    expect(screen.getByText(/Royal Blood — Ten Over Ten/)).toBeInTheDocument();
    expect(screen.getByText(/Estimated time/)).toBeInTheDocument();

    // Deselect all then reselect all
    fireEvent.click(screen.getByRole("button", { name: "Deselect All" }));
    expect(screen.getByRole("button", { name: /Scrobble Selected \(0\)/ })).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Select All" }));

    // Uncheck second track so only Oasis is scrobbled
    const checkboxes = screen.getAllByRole("checkbox");
    fireEvent.click(checkboxes[1]);

    fireEvent.click(screen.getByRole("button", { name: "Scrobble Selected (1)" }));
    await waitFor(() => {
      expect(screen.getByText("Scrobbled 1 tracks (0 duplicates skipped).")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: "Create Spotify Playlist (1)" }));
    await waitFor(() => {
      expect(screen.getByText(/Created playlist/)).toBeInTheDocument();
    });
  });
});
