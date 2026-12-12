import { useEffect, useState } from "react";
import { readSession } from "../session";
import {
  flushScrobbleQueue,
  getQueuedScrobbles,
  OFFLINE_QUEUE_EVENT,
} from "../utils/offlineScrobbleQueue";

export default function OfflineBanner() {
  const [offline, setOffline] = useState(
    () => typeof navigator !== "undefined" && navigator.onLine === false
  );
  const [queuedCount, setQueuedCount] = useState(() => getQueuedScrobbles().length);
  const [syncedMessage, setSyncedMessage] = useState("");

  useEffect(() => {
    let timer = null;

    const tryFlush = async () => {
      const queued = getQueuedScrobbles();
      if (!queued.length) return;
      const session = readSession();
      if (!session?.accessToken) return;
      const apiBase = import.meta.env.VITE_API_BASE_URL || "";
      const { synced } = await flushScrobbleQueue(async (payload) => {
        const res = await fetch(`${apiBase}${payload.endpoint}`, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            Authorization: `Bearer ${session.accessToken}`,
          },
          body: JSON.stringify(payload.body),
        });
        if (!res.ok) {
          const err = new Error(`HTTP ${res.status}`);
          err.status = res.status;
          throw err;
        }
      });
      if (synced > 0) {
        setSyncedMessage(`Synced ${synced} queued scrobble batch${synced === 1 ? "" : "es"}.`);
        if (timer) clearTimeout(timer);
        timer = setTimeout(() => setSyncedMessage(""), 4000);
      }
    };

    const handleOffline = () => setOffline(true);
    const handleOnline = () => {
      setOffline(false);
      void tryFlush();
    };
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
      if (timer) clearTimeout(timer);
      window.removeEventListener("offline", handleOffline);
      window.removeEventListener("online", handleOnline);
      window.removeEventListener(OFFLINE_QUEUE_EVENT, handleQueueChange);
      if (originalFetch) {
        window.fetch = originalFetch;
      }
    };
  }, []);

  if (!offline && queuedCount === 0 && !syncedMessage) return null;

  return (
    <div role="status" aria-live="polite" className="update-banner offline-banner">
      <span className="update-banner__message">
        {offline
          ? queuedCount > 0
            ? `You are offline · ${queuedCount} scrobble${queuedCount === 1 ? "" : "s"} queued for sync.`
            : "You are offline. Live data and saving changes won't work until you reconnect."
          : syncedMessage || `${queuedCount} queued scrobble${queuedCount === 1 ? "" : "s"} pending sync.`}
      </span>
    </div>
  );
}
