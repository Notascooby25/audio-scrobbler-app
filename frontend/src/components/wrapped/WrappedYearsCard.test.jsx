import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import WrappedYearsCard from "./WrappedYearsCard";

vi.mock("../../api/wrapped", () => ({
  fetchWrapped: vi.fn(),
  shareWrapped: vi.fn(),
  revokeWrappedShare: vi.fn(),
}));
vi.mock("./shareLink", () => ({
  copyOrShareWrappedUrl: vi.fn(),
}));

import { fetchWrapped, revokeWrappedShare, shareWrapped } from "../../api/wrapped";
import { copyOrShareWrappedUrl } from "./shareLink";

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

function renderCard() {
  render(
    <MemoryRouter>
      <WrappedYearsCard token="tok" />
    </MemoryRouter>
  );
}

describe("WrappedYearsCard", () => {
  it("lists newest year first with a Play story link", async () => {
    fetchWrapped.mockResolvedValue({
      years: [
        { year: 2026, status: "ready", top_artist: "Artist A" },
        { year: 2025, status: "ready", is_sample: true },
      ],
    });
    renderCard();
    const headings = await screen.findAllByRole("heading", { level: 3 });
    expect(headings.map((h) => h.textContent)).toEqual(["2026 Wrapped", "2025 Wrapped"]);
    expect(screen.getAllByRole("link", { name: "Play story" })[0]).toHaveAttribute(
      "href",
      "/wrapped/2026"
    );
    expect(screen.getByText(/only you can see this/i)).toBeInTheDocument();
  });

  it("shows the unlock date on a locked card, with no link", async () => {
    fetchWrapped.mockResolvedValue({
      years: [{ year: 2099, status: "locked", unlocks_at: "2099-12-31T18:00:00" }],
    });
    renderCard();
    expect(await screen.findByText(/Unlocks 31 December 2099 at 18:00/)).toBeInTheDocument();
    expect(screen.queryByRole("link")).not.toBeInTheDocument();
  });

  it("says it is being made once the unlock time has passed", async () => {
    fetchWrapped.mockResolvedValue({
      years: [{ year: 2020, status: "locked", unlocks_at: "2020-12-31T18:00:00" }],
    });
    renderCard();
    expect(await screen.findByText(/being made now/i)).toBeInTheDocument();
    expect(screen.queryByText(/Unlocks/)).not.toBeInTheDocument();
  });

  it("explains the empty tab when there are no years", async () => {
    fetchWrapped.mockResolvedValue({ years: [] });
    renderCard();
    await waitFor(() => expect(fetchWrapped).toHaveBeenCalled());
    expect(screen.getByText(/first year in review arrives on 31 December/i)).toBeInTheDocument();
    expect(screen.queryByRole("heading", { level: 3 })).not.toBeInTheDocument();
  });

  it("shows the same calm message when the request fails", async () => {
    fetchWrapped.mockRejectedValue(new Error("down"));
    renderCard();
    await waitFor(() => expect(fetchWrapped).toHaveBeenCalled());
    expect(screen.getByText(/first year in review arrives on 31 December/i)).toBeInTheDocument();
  });

  it("shares and stops sharing non-sample years, and hides share controls on sample years", async () => {
    const { fireEvent } = await import("@testing-library/react");
    fetchWrapped.mockResolvedValue({
      years: [
        { year: 2026, status: "ready", is_shared: false },
        { year: 2025, status: "ready", is_sample: true },
      ],
    });
    shareWrapped.mockResolvedValue({ share_token: "tok-2026" });
    copyOrShareWrappedUrl.mockResolvedValue("Link copied");
    revokeWrappedShare.mockResolvedValue(null);

    renderCard();
    const shareButtons = await screen.findAllByRole("button", { name: "Share link" });
    expect(shareButtons).toHaveLength(1);
    expect(screen.queryByRole("button", { name: "Stop sharing" })).not.toBeInTheDocument();

    fireEvent.click(shareButtons[0]);
    expect(await screen.findByText("Link copied")).toBeInTheDocument();
    expect(shareWrapped).toHaveBeenCalledWith({ token: "tok", year: 2026 });

    const stopBtn = await screen.findByRole("button", { name: "Stop sharing" });
    fireEvent.click(stopBtn);
    expect(await screen.findByText("Sharing stopped.")).toBeInTheDocument();
    expect(revokeWrappedShare).toHaveBeenCalledWith({ token: "tok", year: 2026 });
    expect(screen.queryByRole("button", { name: "Stop sharing" })).not.toBeInTheDocument();
  });
});
