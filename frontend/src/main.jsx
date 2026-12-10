import React from "react";
import ReactDOM from "react-dom/client";

import App from "./App.jsx";
import "./layers.css";
import "./base-layer.css";
import { detectInitialSkin } from "./skins/useSkin";
import { loadSkinAssets } from "./skins/loadSkinAssets";

if ("serviceWorker" in navigator) {
  window.addEventListener("load", () => {
    navigator.serviceWorker.register("/service-worker.js").catch(() => {});
  });
}

const initialSkin = detectInitialSkin();

function renderApp() {
  const rootEl = document.getElementById("root");
  if (!rootEl) return;
  ReactDOM.createRoot(rootEl).render(
    <React.StrictMode>
      <App />
    </React.StrictMode>
  );
}

loadSkinAssets(initialSkin).finally(renderApp);
