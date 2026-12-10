const loadedSkins = new Map();

/**
 * Dynamically loads a skin's stylesheet and self-hosted fonts once on demand
 * so users only download assets for the skin they actually use.
 */
export function loadSkinAssets(skinId) {
  if (skinId === "classic" || !skinId) {
    return Promise.resolve();
  }
  if (loadedSkins.has(skinId)) {
    return loadedSkins.get(skinId);
  }

  let promise;
  if (skinId === "timeline") {
    promise = Promise.all([
      import("@fontsource/schibsted-grotesk/400.css"),
      import("@fontsource/schibsted-grotesk/500.css"),
      import("@fontsource/schibsted-grotesk/600.css"),
      import("@fontsource/schibsted-grotesk/700.css"),
      import("./timeline/timeline-layer.css"),
    ]);
  } else if (skinId === "sleeve") {
    promise = Promise.all([
      import("@fontsource/young-serif/400.css"),
      import("@fontsource/hanken-grotesk/400.css"),
      import("@fontsource/hanken-grotesk/500.css"),
      import("@fontsource/hanken-grotesk/600.css"),
      import("@fontsource/hanken-grotesk/700.css"),
      import("./sleeve/sleeve-layer.css"),
    ]);
  } else {
    return Promise.resolve();
  }

  loadedSkins.set(skinId, promise);
  return promise;
}
