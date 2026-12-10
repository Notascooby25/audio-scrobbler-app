import { Suspense } from "react";
import { Outlet } from "react-router-dom";
import HeaderNav from "./HeaderNav";
import Footer from "./Footer";
import Slot from "../skins/Slot";
import UpdateBanner from "./UpdateBanner";
import OfflineBanner from "./OfflineBanner";
import WrappedBanner from "./wrapped/WrappedBanner";

function RouteFallback() {
  return (
    <div className="panel" role="status" aria-busy="true">
      <p className="notice">Loading…</p>
    </div>
  );
}

export default function Layout() {
  return (
    <main className="app-shell">
      <a href="#main-content" className="skip-link">
        Skip to main content
      </a>
      <OfflineBanner />
      <UpdateBanner />
      <WrappedBanner />
      <Slot name="appNav" fallback={<HeaderNav />} />
      <div id="main-content" className="app-content" tabIndex={-1}>
        <Suspense fallback={<RouteFallback />}>
          <Outlet />
        </Suspense>
      </div>
      <Footer />
    </main>
  );
}
