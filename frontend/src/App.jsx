import { lazy, useEffect, useState } from "react";
import { BrowserRouter, Routes, Route, Navigate, useLocation } from "react-router-dom";
import Layout from "./components/Layout";
import HomePage from "./pages/HomePage";
import LibraryPage from "./pages/LibraryPage";
import OverviewPage from "./pages/OverviewPage";
import { fetchUserSettings } from "./api";
import { readSession } from "./session";
import { SkinProvider } from "./skins/useSkin";
import Slot from "./skins/Slot";

const FollowingPage = lazy(() => import("./pages/FollowingPage"));
const ProfilePage = lazy(() => import("./pages/ProfilePage"));
const ReportsPage = lazy(() => import("./pages/ReportsPage"));
const WrappedPage = lazy(() => import("./pages/WrappedPage"));
const SharedWrappedPage = lazy(() => import("./pages/SharedWrappedPage"));
const SettingsPage = lazy(() => import("./pages/SettingsPage"));
const ChangelogPage = lazy(() => import("./pages/ChangelogPage"));
const SetlistsPage = lazy(() => import("./components/setlists/SetlistsPage"));
const SetlistGigPage = lazy(() => import("./components/setlists/SetlistGigPage"));
const RecommendationsPage = lazy(() => import("./pages/RecommendationsPage"));

function RedirectWithSearch({ to }) {
  const location = useLocation();
  return <Navigate to={`${to}${location.search}`} replace />;
}

export default function App() {
  const session = readSession();
  const [skinPreference, setSkinPreference] = useState(null);

  useEffect(() => {
    if (session?.accessToken) {
      fetchUserSettings({ token: session.accessToken })
        .then((settings) => {
          if (settings.theme) {
            localStorage.setItem("audio-scrobbler-theme", settings.theme);
            document.documentElement.setAttribute("data-theme", settings.theme);
          }
          if (settings.accent_color) {
            localStorage.setItem("audio-scrobbler-accent", settings.accent_color);
            document.documentElement.setAttribute("data-accent", settings.accent_color);
          }
          if (settings.skin) {
            const hasUrlOverride = Boolean(
              new URLSearchParams(window.location?.search || "").get("skin")
            );
            if (!hasUrlOverride) {
              localStorage.setItem("audio-scrobbler-skin", settings.skin);
              setSkinPreference(settings.skin);
            }
          }
        })
        .catch(() => {});
    }
  }, [session?.accessToken]);

  return (
    <SkinProvider initialSkin={skinPreference}>
      <BrowserRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <Routes>
          <Route element={<Layout />}>
            <Route
              path="/"
              element={
                !session?.accessToken ? (
                  <Navigate to="/connect" replace />
                ) : (
                  <Slot name="todayPage" fallback={<RedirectWithSearch to="/play" />} />
                )
              }
            />
            <Route path="/connect" element={<HomePage />} />
            <Route path="/play" element={<OverviewPage />} />
            <Route path="/overview" element={<RedirectWithSearch to="/play" />} />
            <Route path="/library" element={<LibraryPage />} />
            <Route path="/gigs" element={<SetlistsPage />} />
            <Route path="/setlists" element={<RedirectWithSearch to="/gigs" />} />
            {/* Not under /setlists/: that prefix is proxied to the API by nginx and Vite */}
            <Route path="/gigs/:concertId" element={<SetlistGigPage />} />
            <Route path="/reports" element={<ReportsPage />} />
            <Route path="/wrapped/share/:token" element={<SharedWrappedPage />} />
            <Route path="/wrapped/:year" element={<WrappedPage />} />
            <Route path="/profile" element={<ProfilePage />} />
            <Route path="/profile/:userId" element={<ProfilePage />} />
            <Route path="/following" element={<FollowingPage />} />
            <Route path="/friend-recommendations" element={<RecommendationsPage />} />
            <Route path="/settings" element={<SettingsPage />} />
            <Route path="/changelog" element={<ChangelogPage />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </SkinProvider>
  );
}
