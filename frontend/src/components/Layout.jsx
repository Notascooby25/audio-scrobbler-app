import { Outlet } from "react-router-dom";
import HeaderNav from "./HeaderNav";
import Footer from "./Footer";
import Slot from "../skins/Slot";
import UpdateBanner from "./UpdateBanner";
import OfflineBanner from "./OfflineBanner";
import WrappedBanner from "./wrapped/WrappedBanner";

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
        <Outlet />
      </div>
      <Footer />
    </main>
  );
}
