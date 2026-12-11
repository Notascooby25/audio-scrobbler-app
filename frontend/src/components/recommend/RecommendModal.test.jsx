import React from "react";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { describe, it, expect, vi, afterEach } from "vitest";
import { cleanup } from "@testing-library/react";
import RecommendModal from "./RecommendModal";
import * as api from "../../api";

afterEach(() => cleanup());

describe("RecommendModal", () => {
  const item = {
    itemType: "track",
    title: "Glasgow",
    artist: "The Snuts",
    album: "W.L.",
    imageUrl: "https://example.com/art.jpg",
    spotifyUri: "spotify:track:12345",
  };

  it("loads following list and sends recommendation", async () => {
    vi.spyOn(api, "fetchFollowing").mockResolvedValue({
      results: [
        { id: 2, display_name: "Bob", username: "bob" },
        { id: 3, display_name: "Charlie", username: "charlie" },
      ],
    });
    const sendSpy = vi.spyOn(api, "sendRecommendation").mockResolvedValue({ id: 10 });
    const onClose = vi.fn();

    render(<RecommendModal token="test-token" item={item} onClose={onClose} />);

    expect(screen.getByText(/Recommend to a Friend/i)).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByText("Bob")).toBeInTheDocument();
      expect(screen.getByText("Charlie")).toBeInTheDocument();
    });

    // Select Bob
    fireEvent.click(screen.getByText("Bob"));

    // Add optional note
    const textarea = screen.getByPlaceholderText(/Add a note/i);
    fireEvent.change(textarea, { target: { value: "Listen to track 3!" } });

    // Click Send
    const sendBtn = screen.getByRole("button", { name: /Send Recommendation/i });
    fireEvent.click(sendBtn);

    await waitFor(() => {
      expect(sendSpy).toHaveBeenCalledWith({
        token: "test-token",
        payload: {
          receiver_id: 2,
          item_type: "track",
          title: "Glasgow",
          artist_name: "The Snuts",
          album_name: "W.L.",
          image_url: "https://example.com/art.jpg",
          spotify_uri: "spotify:track:12345",
          spotify_url: null,
          note: "Listen to track 3!",
        },
      });
      expect(screen.getByText("Message sent!")).toBeInTheDocument();
    });
    await waitFor(() => expect(onClose).toHaveBeenCalled(), { timeout: 2000 });
  });

  it("displays error message if sending recommendation fails", async () => {
    vi.spyOn(api, "fetchFollowing").mockResolvedValue({
      results: [{ id: 2, display_name: "Bob", username: "bob" }],
    });
    vi.spyOn(api, "sendRecommendation").mockRejectedValue(
      new Error("You can only recommend music to users you follow")
    );
    const onClose = vi.fn();

    render(<RecommendModal token="test-token" item={item} onClose={onClose} />);

    await waitFor(() => {
      expect(screen.getByText("Bob")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText("Bob"));
    fireEvent.click(screen.getByRole("button", { name: /Send Recommendation/i }));

    await waitFor(() => {
      expect(
        screen.getByText("You can only recommend music to users you follow")
      ).toBeInTheDocument();
    });
    expect(onClose).not.toHaveBeenCalled();
  });

  it("derives spotify_uri and spotify_url from spotifyTrackId when sharing a track", async () => {
    vi.spyOn(api, "fetchFollowing").mockResolvedValue({
      results: [{ id: 2, display_name: "Bob", username: "bob" }],
    });
    const sendSpy = vi.spyOn(api, "sendRecommendation").mockResolvedValue({ id: 11 });
    const onClose = vi.fn();

    render(
      <RecommendModal
        token="test-token"
        item={{
          itemType: "track",
          title: "Slow Show",
          artist: "The National",
          album: "Boxer",
          spotifyTrackId: "0XnhTgURxJoXS2SYsc74V7",
        }}
        onClose={onClose}
      />
    );

    await waitFor(() => expect(screen.getByText("Bob")).toBeInTheDocument());
    fireEvent.click(screen.getByText("Bob"));
    fireEvent.click(screen.getByRole("button", { name: /Send Recommendation/i }));

    await waitFor(() => {
      expect(sendSpy).toHaveBeenCalledWith({
        token: "test-token",
        payload: expect.objectContaining({
          item_type: "track",
          spotify_uri: "spotify:track:0XnhTgURxJoXS2SYsc74V7",
          spotify_url: "https://open.spotify.com/track/0XnhTgURxJoXS2SYsc74V7",
        }),
      });
    });
  });

  it("requires selecting a friend before sending and shows inline hint", async () => {
    vi.spyOn(api, "fetchFollowing").mockResolvedValue({
      results: [{ id: 2, display_name: "Bob", username: "bob" }],
    });
    const sendSpy = vi.spyOn(api, "sendRecommendation").mockResolvedValue({ id: 12 });
    const onClose = vi.fn();

    render(<RecommendModal token="test-token" item={item} onClose={onClose} />);

    const bobRadio = await screen.findByRole("radio", { name: "Bob" });
    expect(bobRadio).toHaveAttribute("aria-checked", "false");

    const sendBtn = screen.getByRole("button", { name: /Send Recommendation/i });
    expect(sendBtn).toBeDisabled();
    expect(screen.getByText("Select a friend above to send.")).toBeInTheDocument();

    // Even if form submit is triggered directly, it blocks sending and shows an error
    fireEvent.submit(sendBtn.closest("form"));
    expect(screen.getByRole("alert")).toHaveTextContent("Please select a friend first");
    expect(sendSpy).not.toHaveBeenCalled();

    // Selecting Bob clears the error/hint and enables Send
    fireEvent.click(bobRadio);
    expect(bobRadio).toHaveAttribute("aria-checked", "true");
    expect(screen.queryByText("Select a friend above to send.")).not.toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(sendBtn).not.toBeDisabled();
  });

  it("closes on Escape key", async () => {
    vi.spyOn(api, "fetchFollowing").mockResolvedValue({ results: [] });
    const onClose = vi.fn();

    render(<RecommendModal token="test-token" item={item} onClose={onClose} />);

    fireEvent.keyDown(window, { key: "Escape" });
    expect(onClose).toHaveBeenCalledTimes(1);
  });
});
