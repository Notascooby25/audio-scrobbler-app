import React from "react";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import RecommendationsPage from "./RecommendationsPage";
import * as api from "../api";
import * as session from "../session";

const receivedPayload = {
  items: [
    {
      id: 1,
      sender_id: 2,
      receiver_id: 1,
      sender_name: "Alice",
      receiver_name: "Tester",
      item_type: "track",
      title: "Glasgow",
      artist_name: "The Snuts",
      album_name: "W.L.",
      note: "Play it loud",
      status: "listened",
      rating: null,
      reply_note: null,
      created_at: "2026-12-18T12:00:00Z",
    },
  ],
  stats: {
    total: 1,
    thumbs_up: 0,
    thumbs_down: 0,
    unrated: 1,
    hit_rate_pct: null,
  },
};

const sentPayload = {
  items: [
    {
      id: 2,
      sender_id: 1,
      receiver_id: 3,
      sender_name: "Tester",
      receiver_name: "Bob",
      item_type: "album",
      title: "Blue Lines",
      artist_name: "Massive Attack",
      note: "Classic",
      status: "listened",
      rating: "up",
      reply_note: "Loved every track",
      created_at: "2026-12-17T10:00:00Z",
    },
  ],
  stats: {
    total: 1,
    thumbs_up: 1,
    thumbs_down: 0,
    unrated: 0,
    hit_rate_pct: 100,
  },
};

describe("RecommendationsPage", () => {
  beforeEach(() => {
    vi.spyOn(session, "readSession").mockReturnValue({
      accessToken: "test-token",
      userId: 1,
      username: "tester",
    });
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("shows received recommendations, lets user rate thumbs up and add a reply", async () => {
    const historySpy = vi
      .spyOn(api, "fetchRecommendationHistory")
      .mockResolvedValue(receivedPayload);
    const feedbackSpy = vi
      .spyOn(api, "updateRecommendationFeedback")
      .mockResolvedValueOnce({
        ...receivedPayload.items[0],
        rating: "up",
        reply_note: null,
      })
      .mockResolvedValueOnce({
        ...receivedPayload.items[0],
        rating: "up",
        reply_note: "Great pick!",
      });

    render(
      <MemoryRouter initialEntries={["/friend-recommendations"]}>
        <RecommendationsPage />
      </MemoryRouter>
    );

    await waitFor(() => expect(screen.getByText("Glasgow")).toBeInTheDocument());
    expect(historySpy).toHaveBeenCalledWith({ token: "test-token", direction: "received" });

    fireEvent.click(screen.getByRole("button", { name: "Thumbs up: Glasgow" }));
    await waitFor(() =>
      expect(feedbackSpy).toHaveBeenCalledWith({
        token: "test-token",
        recommendationId: 1,
        rating: "up",
      })
    );

    fireEvent.click(screen.getByRole("button", { name: "Add reply" }));
    fireEvent.change(screen.getByPlaceholderText("Write a quick reply..."), {
      target: { value: "Great pick!" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save reply" }));

    await waitFor(() =>
      expect(feedbackSpy).toHaveBeenCalledWith({
        token: "test-token",
        recommendationId: 1,
        replyNote: "Great pick!",
      })
    );
  });

  it("switches to Sent tab and displays thumbs up stats and friend reply", async () => {
    vi.spyOn(api, "fetchRecommendationHistory").mockImplementation(async ({ direction }) =>
      direction === "sent" ? sentPayload : receivedPayload
    );

    render(
      <MemoryRouter initialEntries={["/friend-recommendations"]}>
        <RecommendationsPage />
      </MemoryRouter>
    );

    await waitFor(() => expect(screen.getByText("Glasgow")).toBeInTheDocument());
    fireEvent.click(screen.getByRole("tab", { name: "Sent" }));

    await waitFor(() => expect(screen.getByText("Blue Lines")).toBeInTheDocument());
    expect(screen.getByText("100%")).toBeInTheDocument();
    expect(screen.getByText(/Bob replied:/)).toBeInTheDocument();
  });
});
