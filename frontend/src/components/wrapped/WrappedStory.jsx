import { useEffect, useMemo, useRef, useState } from "react";
import "./wrapped.css";
import { buildSlides } from "./buildSlides";
import { changedSlideIds } from "./changedSlides";
import ShareSlideButton from "./ShareSlideButton";
import { useDialogAccessibility } from "../ModalDialog";

// The full-screen story. Tap the right side (or press the right arrow) to go on, the left side to go back.
// Slides never move on by themselves, so there is nothing to pause.
export default function WrappedStory({
  snapshot,
  ownerName = null,
  isShared = false,
  onShareLink = null,
  onRevokeShare = null,
  onClose,
}) {
  const slides = useMemo(() => buildSlides(snapshot, { ownerName }), [snapshot, ownerName]);
  const updated = useMemo(() => changedSlideIds(snapshot.changed), [snapshot.changed]);
  // The progress bar is split in two (music, then gigs), so the two parts are clear at a glance.
  const groups = useMemo(() => {
    const byPart = new Map();
    slides.forEach((item, position) => {
      if (!byPart.has(item.part)) byPart.set(item.part, { part: item.part, items: [] });
      byPart.get(item.part).items.push({ item, position });
    });
    return [...byPart.values()];
  }, [slides]);
  const [index, setIndex] = useState(0);
  const [linkStatus, setLinkStatus] = useState("");
  const [linkBusy, setLinkBusy] = useState(false);
  const rootRef = useRef(null);
  const last = slides.length - 1;
  const slide = slides[index];
  const storyLabel = ownerName
    ? `${ownerName}'s ${snapshot.year} Wrapped`
    : `Your ${snapshot.year} Wrapped`;

  useDialogAccessibility(rootRef, { isOpen: true, onClose });

  // Cover art comes from other websites and can be slow, so ask for all of it as soon as the story opens and
  // later slides are ready by the time you reach them.
  useEffect(() => {
    const urls = new Set();
    const collect = (value) => {
      if (Array.isArray(value)) value.forEach(collect);
      else if (value && typeof value === "object") {
        if (typeof value.artwork_url === "string" && value.artwork_url) urls.add(value.artwork_url);
        Object.values(value).forEach(collect);
      }
    };
    collect(snapshot.music);
    urls.forEach((url) => {
      const image = new Image();
      image.referrerPolicy = "no-referrer"; // same as the cover itself, so the browser reuses the download
      image.src = url;
    });
  }, [snapshot]);

  useEffect(() => {
    function onKey(event) {
      if (event.key === "ArrowRight") setIndex((value) => Math.min(value + 1, last));
      else if (event.key === "ArrowLeft") setIndex((value) => Math.max(value - 1, 0));
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [last]);

  async function handleShareLink() {
    if (!onShareLink || linkBusy) return;
    setLinkBusy(true);
    setLinkStatus("");
    try {
      const status = await onShareLink();
      if (status) setLinkStatus(status);
    } catch {
      setLinkStatus("Couldn't share link");
    } finally {
      setLinkBusy(false);
    }
  }

  async function handleRevokeShare() {
    if (!onRevokeShare || linkBusy) return;
    setLinkBusy(true);
    setLinkStatus("");
    try {
      await onRevokeShare();
      setLinkStatus("Sharing stopped");
    } catch {
      setLinkStatus("Couldn't stop sharing");
    } finally {
      setLinkBusy(false);
    }
  }

  return (
    <div
      ref={rootRef}
      className={`wrapped-story wrapped-tone-${slide.tone}`}
      role="dialog"
      aria-modal="true"
      aria-label={storyLabel}
      tabIndex={-1}
    >
      <div className={`wrapped-frame wrapped-tone-${slide.tone}`}>
        <div
          className="wrapped-progress"
          role="progressbar"
          aria-label="Slide position"
          aria-valuemin={1}
          aria-valuemax={slides.length}
          aria-valuenow={index + 1}
        >
          {groups.map((group) => (
            <div
              key={group.part}
              className="wrapped-progress-group"
              data-part={group.part}
              style={{ flex: group.items.length }}
            >
              {group.items.map(({ item, position }) => (
                <span key={item.id} data-done={position <= index ? "true" : "false"} />
              ))}
            </div>
          ))}
        </div>
        {slide.label && <p className="wrapped-section-label">{slide.label}</p>}
        <button type="button" className="wrapped-close" onClick={onClose}>
          Close
        </button>
        <div className="wrapped-slide" key={slide.id}>
          {snapshot.stage === "preview" && (
            <p className="wrapped-updated">
              Preview: the final version, with accurate data for the whole year, is available on 1
              January
            </p>
          )}
          {updated.has(slide.id) && <p className="wrapped-updated">Updated with the full year</p>}
          {slide.node}
        </div>
        <button
          type="button"
          className="wrapped-tap wrapped-tap-prev"
          aria-label="Previous slide"
          disabled={index === 0}
          onClick={() => setIndex((value) => Math.max(value - 1, 0))}
        />
        <button
          type="button"
          className="wrapped-tap wrapped-tap-next"
          aria-label="Next slide"
          disabled={index === last}
          onClick={() => setIndex((value) => Math.min(value + 1, last))}
        />
        <div className="wrapped-actions">
          <ShareSlideButton
            slide={slide.node}
            tone={slide.tone}
            filename={`wrapped-${snapshot.year}-${slide.id}.png`}
          />
          {onShareLink && (
            <button
              type="button"
              className="wrapped-share"
              disabled={linkBusy}
              onClick={handleShareLink}
            >
              {linkBusy ? "Sharing…" : "Share link"}
            </button>
          )}
          {isShared && onRevokeShare && (
            <button
              type="button"
              className="wrapped-share"
              disabled={linkBusy}
              onClick={handleRevokeShare}
            >
              Stop sharing
            </button>
          )}
        </div>
        {linkStatus && (
          <p className="wrapped-share-message" role="status">
            {linkStatus}
          </p>
        )}
      </div>
    </div>
  );
}
