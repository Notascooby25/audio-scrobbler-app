import { useEffect, useState } from "react";
import { getQueuedScrobbles, OFFLINE_QUEUE_EVENT } from "../utils/offlineScrobbleQueue";

export default function OfflineBanner() {
  const [offline, setOffline] = useState(
    () => typeof navigator !== "undefined" && navigator.onLine === false
  );
  const [queuedCount, setQueuedCount] = useState(() => getQueuedScrobbles().length);

  useEffect(() => {
    const handleOffline = () => setOffline(true);
    const handleOnline = () => setOffline(false);
    const handleQueueChange = (e) => {
      setQueuedCount(e?.detail?.count ?? getQueuedScrobbles().length);
    };

    window.addEventListener("offline", handleOffline);
    window.addEventListener("online", handleOnline);
    window.addEventListener(OFFLINE_QUEUE_EVENT, handleQueueChange);

    const originalFetch = typeof window.fetch === "function" ? window.fetch.bind(window) : null;
    if (originalFetch) {
      window.fetch = async (...args) => {
        try {
          const response = await originalFetch(...args);
          setOffline(false);
          return response;
        } catch (err) {
          if (err instanceof TypeError) {
            setOffline(true);
          }
          throw err;
        }
      };
    }

    return () => {
      window.removeEventListener("offline", handleOffline);
      window.removeEventListener("online", handleOnline);
      window.removeEventListener(OFFLINE_QUEUE_EVENT, handleQueueChange);
      if (originalFetch) {
        window.fetch = originalFetch;
      }
    };
  }, []);

  if (!offline && queuedCount === 0) return null;

  return (
    <div role="status" aria-live="polite" className="update-banner offline-banner">
      <span className="update-banner__message">
        {offline
          ? queuedCount > 0
            ? `You are offline · ${queuedCount} scrobble${queuedCount === 1 ? "" : "s"} queued for sync.`
            : "You are offline. Live data and saving changes won't work until you reconnect."
          : `${queuedCount} queued scrobble${queuedCount === 1 ? "" : "s"} pending sync.`}
      </span>
    </div>
  );
}
