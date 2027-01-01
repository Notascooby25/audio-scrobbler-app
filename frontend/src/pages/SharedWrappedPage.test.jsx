import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import SharedWrappedPage from "./SharedWrappedPage";
import { sampleSnapshot } from "../components/wrapped/sampleSnapshot";

vi.mock("html-to-image", () => ({ toBlob: vi.fn() }));
vi.mock("../api/wrapped", () => ({
  fetchSharedWrapped: vi.fn(),
}));

import { fetchSharedWrapped } from "../api/wrapped";

function renderShared(token = "abc123") {
  render(
    <MemoryRouter initialEntries={[`/wrapped/share/${token}`]}>
      <Routes>
        <Route path="/wrapped/share/:token" element={<SharedWrappedPage />} />
        <Route path="/" element={<p>Home page</p>} />
      </Routes>
    </MemoryRouter>
  );
}

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

describe("SharedWrappedPage", () => {
  it("loads a shared Wrapped without requiring sign-in and shows the owner's name", async () => {
    fetchSharedWrapped.mockResolvedValue({
      year: 2026,
      owner_name: "Andy",
      data: sampleSnapshot(),
    });
    renderShared("tok-1");
    expect(await screen.findByRole("dialog", { name: "Andy's 2026 Wrapped" })).toBeInTheDocument();
    expect(screen.getByText("Andy's year in music and gigs")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Share link" })).not.toBeInTheDocument();
  });

  it("shows a calm message when the shared link has been stopped or does not exist", async () => {
    fetchSharedWrapped.mockRejectedValue(Object.assign(new Error("nope"), { status: 404 }));
    renderShared("gone");
    expect(await screen.findByText(/isn't available anymore/i)).toBeInTheDocument();
  });
});
