import { useEffect, useRef, useState } from "react";
import { toBlob } from "html-to-image";
import { useDialogAccessibility } from "../ModalDialog";
import GigShareCard from "./GigShareCard";

export default function GigShareDialog({
  open,
  onClose,
  selectedYear = "all",
  totalGigs = 0,
  totalFestivals = 0,
  travelStats = null,
  liveArtists = [],
  surge = [],
}) {
  const [useMiles, setUseMiles] = useState(true);
  const [includeDistance, setIncludeDistance] = useState(true);
  const [includeTopVenue, setIncludeTopVenue] = useState(true);
  const [includeTopArtists, setIncludeTopArtists] = useState(true);
  const [includeLiveSurge, setIncludeLiveSurge] = useState(true);

  const [rendering, setRendering] = useState(false);
  const [imageUrl, setImageUrl] = useState(null);
  const [imageBlob, setImageBlob] = useState(null);
  const [error, setError] = useState("");
  const [copied, setCopied] = useState(false);

  const cardRef = useRef(null);
  const dialogRef = useRef(null);
  const generationRef = useRef(0);
  useDialogAccessibility(dialogRef, { isOpen: Boolean(open), onClose });

  useEffect(() => {
    if (!open) return;
    setError("");
    setCopied(false);
  }, [open]);

  useEffect(() => {
    if (!open || !cardRef.current) return;
    const gen = ++generationRef.current;
    setRendering(true);
    setError("");

    const timer = setTimeout(async () => {
      try {
        const blob = await toBlob(cardRef.current, {
          pixelRatio: 2,
          cacheBust: true,
        });
        if (gen !== generationRef.current) return;
        if (!blob) {
          setError("Could not generate share image.");
          setRendering(false);
          return;
        }
        const url = URL.createObjectURL(blob);
        setImageBlob(blob);
        setImageUrl((prev) => {
          if (prev) URL.revokeObjectURL(prev);
          return url;
        });
      } catch (err) {
        if (gen === generationRef.current) {
          setError(err?.message || "Failed to render share image.");
        }
      } finally {
        if (gen === generationRef.current) {
          setRendering(false);
        }
      }
    }, 80);

    return () => clearTimeout(timer);
  }, [
    open,
    selectedYear,
    totalGigs,
    totalFestivals,
    travelStats,
    liveArtists,
    surge,
    useMiles,
    includeDistance,
    includeTopVenue,
    includeTopArtists,
    includeLiveSurge,
  ]);

  useEffect(() => {
    return () => {
      if (imageUrl) URL.revokeObjectURL(imageUrl);
    };
  }, [imageUrl]);

  if (!open) return null;

  const handleDownload = () => {
    if (!imageUrl) return;
    const a = document.createElement("a");
    a.href = imageUrl;
    a.download = `gig-report-${selectedYear}.png`;
    a.click();
  };

  const handleCopy = async () => {
    if (!imageBlob || !navigator.clipboard?.write) return;
    try {
      await navigator.clipboard.write([new ClipboardItem({ "image/png": imageBlob })]);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      setError("Copy to clipboard is not supported in this browser.");
    }
  };

  const handleNativeShare = async () => {
    if (!imageBlob || !navigator.share) return;
    try {
      const file = new File([imageBlob], `gig-report-${selectedYear}.png`, {
        type: "image/png",
      });
      await navigator.share({
        title: `Gig Report (${selectedYear === "all" ? "All Time" : selectedYear})`,
        files: [file],
      });
    } catch (err) {
      if (err?.name !== "AbortError") {
        setError("Sharing failed.");
      }
    }
  };

  const enabledStats = {
    distance: includeDistance,
    topVenue: includeTopVenue,
    topArtists: includeTopArtists,
    liveSurge: includeLiveSurge,
  };

  return (
    <div className="modal-backdrop" role="presentation" onClick={onClose}>
      <div
        ref={dialogRef}
        className="modal-dialog share-dialog"
        role="dialog"
        aria-modal="true"
        aria-label="Share Gig Report"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="modal-header">
          <h2>Share Gig Report</h2>
          <button type="button" className="modal-close" onClick={onClose} aria-label="Close">
            ×
          </button>
        </div>

        <div className="share-dialog-controls">
          <div className="share-control-group">
            <label>
              <input
                type="checkbox"
                checked={includeDistance}
                onChange={(e) => setIncludeDistance(e.target.checked)}
              />{" "}
              Total Distance (There &amp; Back)
            </label>
            <label>
              <input
                type="checkbox"
                checked={includeTopVenue}
                onChange={(e) => setIncludeTopVenue(e.target.checked)}
              />{" "}
              Top Venue
            </label>
            <label>
              <input
                type="checkbox"
                checked={includeTopArtists}
                onChange={(e) => setIncludeTopArtists(e.target.checked)}
              />{" "}
              Top 3 Artists
            </label>
            <label>
              <input
                type="checkbox"
                checked={includeLiveSurge}
                onChange={(e) => setIncludeLiveSurge(e.target.checked)}
              />{" "}
              Live Surge
            </label>
          </div>

          <div className="share-control-group">
            <button
              type="button"
              className="secondary-btn"
              onClick={() => setUseMiles((prev) => !prev)}
            >
              Units: {useMiles ? "Miles" : "Kilometres"}
            </button>
          </div>
        </div>

        {error && (
          <p className="notice notice-error" role="alert">
            {error}
          </p>
        )}

        <div className="share-preview-area">
          {rendering && !imageUrl ? (
            <p className="notice">Generating share card…</p>
          ) : imageUrl ? (
            <img
              src={imageUrl}
              alt="Gig report share card preview"
              style={{ maxWidth: "100%", borderRadius: "var(--radius-md)" }}
            />
          ) : null}
        </div>

        <div className="share-card-offscreen" aria-hidden="true">
          <div ref={cardRef}>
            <GigShareCard
              selectedYear={selectedYear}
              totalGigs={totalGigs}
              totalFestivals={totalFestivals}
              travelStats={travelStats}
              liveArtists={liveArtists}
              surge={surge}
              useMiles={useMiles}
              enabledStats={enabledStats}
            />
          </div>
        </div>

        <div className="modal-actions">
          <button type="button" className="secondary-btn" onClick={handleDownload} disabled={!imageUrl}>
            Download PNG
          </button>
          {typeof navigator !== "undefined" && navigator.clipboard?.write && (
            <button type="button" className="secondary-btn" onClick={handleCopy} disabled={!imageBlob}>
              {copied ? "Copied!" : "Copy Image"}
            </button>
          )}
          {typeof navigator !== "undefined" && navigator.share && (
            <button
              type="button"
              className="primary-btn"
              onClick={handleNativeShare}
              disabled={!imageBlob}
            >
              Share
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
