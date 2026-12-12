const QUEUE_KEY = "audio_scrobbler_offline_queue";
const EVENT_NAME = "audio_scrobbler_queue_changed";

export function getQueuedScrobbles() {
  try {
    const raw = window.localStorage.getItem(QUEUE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

function saveQueue(items) {
  try {
    window.localStorage.setItem(QUEUE_KEY, JSON.stringify(items));
    window.dispatchEvent(new CustomEvent(EVENT_NAME, { detail: { count: items.length } }));
  } catch {
    // Ignore storage quota errors
  }
}

export function enqueueScrobble(payload) {
  const current = getQueuedScrobbles();
  const next = [
    ...current,
    {
      id: `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
      queuedAt: new Date().toISOString(),
      payload,
    },
  ];
  saveQueue(next);
  return next.length;
}

export async function flushScrobbleQueue(submitFn) {
  const current = getQueuedScrobbles();
  if (!current.length) return { synced: 0, remaining: 0 };
  const remaining = [];
  let synced = 0;
  for (const item of current) {
    try {
      await submitFn(item.payload);
      synced += 1;
    } catch (err) {
      const status = err?.status;
      if (
        err instanceof TypeError ||
        (typeof navigator !== "undefined" && navigator.onLine === false) ||
        status === 401 ||
        status === 403 ||
        (typeof status === "number" && status >= 500)
      ) {
        remaining.push(item);
      }
    }
  }
  saveQueue(remaining);
  return { synced, remaining: remaining.length };
}

export const OFFLINE_QUEUE_EVENT = EVENT_NAME;
