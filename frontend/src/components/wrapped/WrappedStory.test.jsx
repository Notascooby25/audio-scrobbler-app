import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import WrappedStory from "./WrappedStory";
import { sampleSnapshot } from "./sampleSnapshot";
import { buildSlides } from "./buildSlides";

vi.mock("html-to-image", () => ({ toBlob: vi.fn() }));

afterEach(() => cleanup());

function position() {
  return Number(screen.getByRole("progressbar").getAttribute("aria-valuenow"));
}

describe("WrappedStory", () => {
  it("starts on the first slide and shows the position", () => {
    const snapshot = sampleSnapshot();
    render(<WrappedStory snapshot={snapshot} onClose={() => {}} />);
    expect(position()).toBe(1);
    expect(screen.getByRole("progressbar")).toHaveAttribute(
      "aria-valuemax",
      String(buildSlides(snapshot).length)
    );
    expect(screen.getByText("Your year in music and gigs")).toBeInTheDocument();
  });

  it("goes on with the right side and back with the left side", () => {
    render(<WrappedStory snapshot={sampleSnapshot()} onClose={() => {}} />);
    fireEvent.click(screen.getByRole("button", { name: "Next slide" }));
    expect(position()).toBe(2);
    fireEvent.click(screen.getByRole("button", { name: "Previous slide" }));
    expect(position()).toBe(1);
  });

  it("can't go back from the first slide or on from the last", () => {
    const snapshot = sampleSnapshot();
    render(<WrappedStory snapshot={snapshot} onClose={() => {}} />);
    expect(screen.getByRole("button", { name: "Previous slide" })).toBeDisabled();
    for (let i = 1; i < buildSlides(snapshot).length; i += 1) {
      fireEvent.keyDown(window, { key: "ArrowRight" });
    }
    expect(screen.getByRole("button", { name: "Next slide" })).toBeDisabled();
  });

  it("works with the arrow keys and closes on Escape", () => {
    const onClose = vi.fn();
    render(<WrappedStory snapshot={sampleSnapshot()} onClose={onClose} />);
    fireEvent.keyDown(window, { key: "ArrowRight" });
    expect(position()).toBe(2);
    fireEvent.keyDown(window, { key: "ArrowLeft" });
    expect(position()).toBe(1);
    fireEvent.keyDown(window, { key: "Escape" });
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it("never moves on by itself", () => {
    vi.useFakeTimers();
    render(<WrappedStory snapshot={sampleSnapshot()} onClose={() => {}} />);
    vi.advanceTimersByTime(120000);
    expect(position()).toBe(1);
    vi.useRealTimers();
  });

  it("tags slides whose numbers changed in the full-year version", () => {
    const snapshot = sampleSnapshot({ changed: ["music.estimated_minutes"] });
    render(<WrappedStory snapshot={snapshot} onClose={() => {}} />);
    expect(screen.queryByText(/updated with the full year/i)).not.toBeInTheDocument();
    fireEvent.keyDown(window, { key: "ArrowRight" }); // Part 1 card
    fireEvent.keyDown(window, { key: "ArrowRight" }); // minutes
    expect(screen.getByText(/updated with the full year/i)).toBeInTheDocument();
  });

  it("splits the progress bar into a music part and a gigs part", () => {
    const snapshot = sampleSnapshot();
    const { container } = render(<WrappedStory snapshot={snapshot} onClose={() => {}} />);
    const groups = container.querySelectorAll(".wrapped-progress-group");
    expect(groups).toHaveLength(2);
    const total = buildSlides(snapshot).length;
    expect(groups[0].children.length + groups[1].children.length).toBe(total);
  });

  it("shows which part you are in", () => {
    const { container } = render(<WrappedStory snapshot={sampleSnapshot()} onClose={() => {}} />);
    expect(container.querySelector(".wrapped-section-label")).toBeNull(); // intro
    fireEvent.keyDown(window, { key: "ArrowRight" });
    expect(container.querySelector(".wrapped-section-label")).toHaveTextContent("Music");
    for (let i = 0; i < 12; i += 1) fireEvent.keyDown(window, { key: "ArrowRight" });
    expect(container.querySelector(".wrapped-section-label")).toHaveTextContent("Gigs");
  });

  it("starts loading every cover as soon as the story opens, so later slides don't wait", () => {
    const requested = [];
    class FakeImage {
      set src(value) {
        requested.push(value);
      }
    }
    vi.stubGlobal("Image", FakeImage);
    const snapshot = sampleSnapshot();
    render(<WrappedStory snapshot={snapshot} onClose={() => {}} />);
    vi.unstubAllGlobals();
    expect(requested).toContain("https://img.example/a.jpg");
    expect(requested).toContain("https://img.example/f1.jpg");
    expect(new Set(requested).size).toBe(requested.length); // each cover asked for once
  });

  it("has a Share button and a Close button", () => {
    render(<WrappedStory snapshot={sampleSnapshot()} onClose={() => {}} />);
    expect(screen.getByRole("button", { name: "Share" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Close" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Share link" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Stop sharing" })).not.toBeInTheDocument();
  });

  it("shows the owner's name when viewing a shared story", () => {
    render(<WrappedStory snapshot={sampleSnapshot()} ownerName="Andy" onClose={() => {}} />);
    expect(screen.getByRole("dialog", { name: "Andy's 2026 Wrapped" })).toBeInTheDocument();
    expect(screen.getByText("Andy's year in music and gigs")).toBeInTheDocument();
  });

  it("renders Share link and Stop sharing when handlers are provided", async () => {
    const onShareLink = vi.fn().mockResolvedValue("Link copied");
    const onRevokeShare = vi.fn().mockResolvedValue(undefined);
    render(
      <WrappedStory
        snapshot={sampleSnapshot()}
        isShared
        onShareLink={onShareLink}
        onRevokeShare={onRevokeShare}
        onClose={() => {}}
      />
    );
    fireEvent.click(screen.getByRole("button", { name: "Share link" }));
    expect(await screen.findByText("Link copied")).toBeInTheDocument();
    expect(onShareLink).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole("button", { name: "Stop sharing" }));
    expect(await screen.findByText("Sharing stopped")).toBeInTheDocument();
    expect(onRevokeShare).toHaveBeenCalledTimes(1);
  });
});
