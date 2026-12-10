import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// In Docker, the backend is at http://backend:8000 (internal DNS).
// For local dev (no Docker), the default of http://localhost:8000 is used.
// Set BACKEND_PROXY_URL in the environment to override.
const backendUrl = process.env.BACKEND_PROXY_URL || "http://localhost:8000";

// Vite rejects requests whose Host header isn't recognized (DNS-rebinding
// protection). Set VITE_ALLOWED_HOSTS (comma-separated) to allow a
// reverse-proxied or tunneled hostname, e.g. a Tailscale Funnel domain.
const allowedHosts = process.env.VITE_ALLOWED_HOSTS
  ? process.env.VITE_ALLOWED_HOSTS.split(",").map((host) => host.trim())
  : undefined;

// Each production build gets an id, baked into the bundle and published in
// version.json, so a running app can tell when a newer build has gone live
// (see src/components/UpdateBanner.jsx). Dev and test have no build id.
const buildId = String(Date.now());

const emitVersionJson = {
  name: "emit-version-json",
  apply: "build",
  generateBundle() {
    this.emitFile({
      type: "asset",
      fileName: "version.json",
      source: JSON.stringify({ build: buildId }),
    });
  },
};

export default defineConfig(({ command }) => ({
  plugins: [react(), emitVersionJson],
  define: command === "build" ? { "import.meta.env.VITE_BUILD_ID": JSON.stringify(buildId) } : {},
  build: {
    rollupOptions: {
      output: {
        manualChunks(id) {
          if (!id.includes("node_modules")) return undefined;
          if (id.includes("recharts") || id.includes("/d3-") || id.includes("victory-vendor")) {
            return "charts";
          }
          if (id.includes("react-dom") || id.includes("react-router") || id.includes("/react/")) {
            return "react-vendor";
          }
          if (id.includes("html-to-image")) {
            return "share-export";
          }
          return undefined;
        },
      },
    },
  },
  server: {
    host: "0.0.0.0",
    port: 5173,
    allowedHosts,
    proxy: {
      "/import": { target: backendUrl, changeOrigin: true },
      "/auth": { target: backendUrl, changeOrigin: true },
      "/analytics": { target: backendUrl, changeOrigin: true },
      "/stats": { target: backendUrl, changeOrigin: true },
      // /library and /reports are also SPA page routes (GET /library, GET
      // /reports) with no bare backend counterpart — only sub-paths like
      // /library/scrobbles or /reports/summary are real API calls. bypass
      // hands the bare route back to Vite's own SPA-fallback middleware
      // instead of proxying it to the backend, where it would 404.
      "/library": {
        target: backendUrl,
        changeOrigin: true,
        bypass: (req) => {
          const path = req.url.split("?")[0];
          if (path === "/library" || path === "/library/") return req.url;
        },
      },
      "/reports": {
        target: backendUrl,
        changeOrigin: true,
        bypass: (req) => {
          const path = req.url.split("?")[0];
          if (path === "/reports" || path === "/reports/") return req.url;
        },
      },
      "/setlists": {
        target: backendUrl,
        changeOrigin: true,
        bypass: (req) => {
          const path = req.url.split("?")[0];
          if (path === "/setlists" || path === "/setlists/") return req.url;
        },
      },
      // The Year Wrapped API. The page itself is /wrapped/:year, which stays with the SPA.
      "/year-reviews": { target: backendUrl, changeOrigin: true },
      "/spotify": { target: backendUrl, changeOrigin: true },
      "/users": { target: backendUrl, changeOrigin: true },
      "/preferences": { target: backendUrl, changeOrigin: true },
      "/blocks": { target: backendUrl, changeOrigin: true },
      "/artwork": { target: backendUrl, changeOrigin: true },
      "/health": { target: backendUrl, changeOrigin: true },
      "/readyz": { target: backendUrl, changeOrigin: true },
      "/tools": { target: backendUrl, changeOrigin: true },
      "/notifications": { target: backendUrl, changeOrigin: true },
      "/jukebox": { target: backendUrl, changeOrigin: true },
      "/recommendations": { target: backendUrl, changeOrigin: true },
    },
  },
}));
