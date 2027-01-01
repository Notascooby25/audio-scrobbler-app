import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import "./wrapped.css";
import { fetchWrapped, revokeWrappedShare, shareWrapped } from "../../api/wrapped";
import { copyOrShareWrappedUrl } from "./shareLink";

const UNLOCK_FORMAT = new Intl.DateTimeFormat("en-GB", {
  dateStyle: "long",
  timeStyle: "short",
  timeZone: "Europe/London",
});

// The server sends naive UTC times with no "Z".
function toDate(iso) {
  const stamp = /[zZ]|[+-]\d\d:?\d\d$/.test(iso) ? iso : `${iso}Z`;
  return new Date(stamp);
}

function formatUnlock(iso) {
  return UNLOCK_FORMAT.format(toDate(iso));
}

function unlockPassed(iso) {
  return toDate(iso).getTime() <= Date.now();
}

// One card per year on the Reports page, newest first. A year that hasn't unlocked yet shows its date.
export default function WrappedYearsCard({ token }) {
  const [years, setYears] = useState([]);
  const [busyYear, setBusyYear] = useState(null);
  const [messages, setMessages] = useState({});

  useEffect(() => {
    if (!token) return undefined;
    let cancelled = false;
    fetchWrapped({ token })
      .then((list) => {
        if (!cancelled) setYears(list.years || []);
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [token]);

  async function handleShare(year) {
    setBusyYear(year);
    setMessages((prev) => ({ ...prev, [year]: "" }));
    try {
      const { share_token: shareToken } = await shareWrapped({ token, year });
      setYears((prev) =>
        prev.map((entry) => (entry.year === year ? { ...entry, is_shared: true } : entry))
      );
      const status = await copyOrShareWrappedUrl(shareToken, year);
      if (status) setMessages((prev) => ({ ...prev, [year]: status }));
    } catch {
      setMessages((prev) => ({ ...prev, [year]: "Couldn't share link." }));
    } finally {
      setBusyYear(null);
    }
  }

  async function handleRevoke(year) {
    setBusyYear(year);
    setMessages((prev) => ({ ...prev, [year]: "" }));
    try {
      await revokeWrappedShare({ token, year });
      setYears((prev) =>
        prev.map((entry) => (entry.year === year ? { ...entry, is_shared: false } : entry))
      );
      setMessages((prev) => ({ ...prev, [year]: "Sharing stopped." }));
    } catch {
      setMessages((prev) => ({ ...prev, [year]: "Couldn't stop sharing." }));
    } finally {
      setBusyYear(null);
    }
  }

  return (
    <section className="wrapped-years" aria-label="Your years in review">
      <h2>Your year in review</h2>
      {!years.length && (
        <p className="wrapped-years__empty">
          Nothing here yet. Your first year in review arrives on 31 December, once you have a year
          of listening or gigs to look back on.
        </p>
      )}
      <ul className="wrapped-years__list">
        {years.map((entry) => (
          <li key={entry.year} className="wrapped-year-card">
            <h3>{entry.year} Wrapped</h3>
            {entry.status === "locked" ? (
              <p>
                {unlockPassed(entry.unlocks_at)
                  ? "Being made now. Check back in a few minutes."
                  : `Unlocks ${formatUnlock(entry.unlocks_at)}`}
              </p>
            ) : (
              <>
                {entry.top_artist && <p>Top artist: {entry.top_artist}</p>}
                {entry.is_sample && <p>Sample: only you can see this</p>}
                {entry.updated && <p>Updated with the full year</p>}
                <div className="wrapped-year-card__actions">
                  <Link to={`/wrapped/${entry.year}`}>Play story</Link>
                  {!entry.is_sample && (
                    <button
                      type="button"
                      className="wrapped-year-card__btn"
                      disabled={busyYear === entry.year}
                      onClick={() => handleShare(entry.year)}
                    >
                      Share link
                    </button>
                  )}
                  {!entry.is_sample && entry.is_shared && (
                    <button
                      type="button"
                      className="wrapped-year-card__btn"
                      disabled={busyYear === entry.year}
                      onClick={() => handleRevoke(entry.year)}
                    >
                      Stop sharing
                    </button>
                  )}
                </div>
                {messages[entry.year] && (
                  <p className="wrapped-year-card__status" role="status">
                    {messages[entry.year]}
                  </p>
                )}
              </>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}
