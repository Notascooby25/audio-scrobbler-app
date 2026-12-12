import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import GigShareCard, { getRoundTripDistance, getTopThreeArtists } from "./GigShareCard";

describe("getRoundTripDistance", () => {
  it("calculates there-and-back distance in miles and km", () => {
    expect(getRoundTripDistance(100, true)).toEqual({ value: 124, unit: "mi" });
    expect(getRoundTripDistance(100, false)).toEqual({ value: 200, unit: "km" });
  });
});

describe("getTopThreeArtists", () => {
  it("ranks artists by play count descending and limits to 3", () => {
    const artists = [
      { artist_name: "Band A", count: 3, play_count: 40 },
      { artist_name: "Band B", count: 1, play_count: 150 },
      { artist_name: "Band C", count: 2, play_count: 90 },
      { artist_name: "Band D", count: 4, play_count: 20 },
    ];
    const top = getTopThreeArtists(artists);
    expect(top.map((a) => a.artist_name)).toEqual(["Band B", "Band C", "Band A"]);
  });
});

describe("GigShareCard", () => {
  it("renders round-trip distance, top venue, top 3 artists, and live surge without badges", () => {
    render(
      <GigShareCard
        selectedYear="2026"
        totalGigs={12}
        totalFestivals={2}
        travelStats={{
          home_set: true,
          total_distance_km: 100,
          venue_royalty: [{ venue_name: "Brixton Academy", gig_count: 4 }],
        }}
        liveArtists={[
          { artist_name: "Artist 1", count: 2, play_count: 120 },
          { artist_name: "Artist 2", count: 1, play_count: 95 },
          { artist_name: "Artist 3", count: 1, play_count: 80 },
          { artist_name: "Artist 4", count: 1, play_count: 10 },
        ]}
        surge={[
          {
            artist_name: "Artist 1",
            change_percent: 240,
            plays_before: 10,
            plays_after: 34,
            venue_name: "Brixton Academy",
          },
        ]}
      />,
    );

    expect(screen.getByText("Gig Report")).toBeTruthy();
    expect(screen.getByText("2026")).toBeTruthy();
    expect(screen.getByText("124 mi")).toBeTruthy();
    expect(screen.getByText("Brixton Academy")).toBeTruthy();
    expect(screen.getByText("Artist 2")).toBeTruthy();
    expect(screen.getByText("Artist 3")).toBeTruthy();
    expect(screen.queryByText("Artist 4")).toBeNull();
    expect(screen.getByText("+240%")).toBeTruthy();
    expect(screen.queryByText(/badge/i)).toBeNull();
  });
});
