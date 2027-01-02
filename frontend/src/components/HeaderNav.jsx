import { useState, useEffect, useRef } from "react";
import { NavLink, useLocation, useNavigate } from "react-router-dom";
import { readSession, clearSession } from "../session";
import { fetchUnreadNotificationCount } from "../api";

const NAV_LINKS = [
  { to: "/play", label: "Play", alsoActive: "/overview" },
  { to: "/library", label: "Library" },
  { to: "/reports", label: "Reports" },
  // A gig's setlist page (/gigs/:id) belongs to the Gigs section
  { to: "/gigs", label: "Gigs", alsoActive: "/setlists" },
];

function UserIcon({ className }) {
  return (
    <svg
      className={className}
      width="18"
      height="18"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2" />
      <circle cx="12" cy="7" r="4" />
    </svg>
  );
}

function LinkPlugIcon({ className }) {
  return (
    <svg
      className={className}
      width="18"
      height="18"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71" />
      <path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71" />
    </svg>
  );
}

function BellIcon({ className }) {
  return (
    <svg
      className={className}
      width="18"
      height="18"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9" />
      <path d="M13.73 21a2 2 0 0 1-3.46 0" />
    </svg>
  );
}

export default function HeaderNav() {
  const [isMenuOpen, setIsMenuOpen] = useState(false);
  const [isAccountMenuOpen, setIsAccountMenuOpen] = useState(false);
  const [unreadCount, setUnreadCount] = useState(0);
  const session = readSession();
  const accountMenuRef = useRef(null);
  const navigate = useNavigate();

  useEffect(() => {
    if (!isAccountMenuOpen) return;

    const handleClickOutside = (e) => {
      if (accountMenuRef.current && !accountMenuRef.current.contains(e.target)) {
        setIsAccountMenuOpen(false);
      }
    };

    const handleKeyDown = (e) => {
      if (e.key === "Escape") {
        setIsAccountMenuOpen(false);
      }
    };

    document.addEventListener("mousedown", handleClickOutside);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("mousedown", handleClickOutside);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [isAccountMenuOpen]);

  useEffect(() => {
    if (!session?.accessToken) return;

    const fetchCount = () => {
      fetchUnreadNotificationCount({ token: session.accessToken })
        .then((data) => setUnreadCount(data.count))
        .catch((err) => console.error("Could not fetch unread count:", err));
    };

    // Fetch immediately on mount
    fetchCount();

    // Poll every 1 minute
    const interval = setInterval(fetchCount, 60 * 1000);

    const handleRead = () => setUnreadCount(0);
    window.addEventListener("notifications_read", handleRead);

    return () => {
      clearInterval(interval);
      window.removeEventListener("notifications_read", handleRead);
    };
  }, [session?.accessToken]);

  const { pathname } = useLocation();
  const linkClassName = ({ isActive }) => (isActive ? "nav-link nav-link-active" : "nav-link");
  const iconLinkClassName = ({ isActive }) =>
    isActive ? "nav-link nav-icon-link nav-link-active" : "nav-link nav-icon-link";
  const navLinkClassName =
    (alsoActive) =>
    ({ isActive }) => {
      const matchesAlso =
        alsoActive === "/"
          ? pathname === "/"
          : Boolean(alsoActive && pathname.startsWith(alsoActive));
      return linkClassName({
        isActive: isActive || matchesAlso,
      });
    };

  const bellAriaLabel =
    unreadCount > 0
      ? `${unreadCount} unread notification${unreadCount === 1 ? "" : "s"}`
      : "Notifications";

  return (
    <header className="topbar">
      <div className="topbar-brand">
        <img src="/logo.png" alt="Audio Scrobbler App" className="topbar-logo" />
      </div>

      <nav
        id="primary-navigation"
        className={isMenuOpen ? "topbar-nav topbar-nav-open" : "topbar-nav"}
        aria-label="Primary navigation"
      >
        <div className="topbar-links">
          {NAV_LINKS.map(({ to, label, alsoActive }) => (
            <NavLink
              key={to}
              to={to}
              className={navLinkClassName(alsoActive)}
              onClick={() => setIsMenuOpen(false)}
            >
              {label}
            </NavLink>
          ))}
        </div>

        <div className="topbar-icons" role="group" aria-label="Account and connections">
          <div className="nav-account-container" ref={accountMenuRef}>
            <button
              type="button"
              className={`nav-link nav-icon-link nav-account-btn ${isAccountMenuOpen ? "nav-link-active" : ""}`}
              aria-label="Account menu"
              aria-haspopup="menu"
              aria-expanded={isAccountMenuOpen}
              onClick={() => setIsAccountMenuOpen((open) => !open)}
            >
              <UserIcon />
            </button>
            {isAccountMenuOpen && (
              <div className="nav-account-dropdown" role="menu" aria-label="Account menu">
                <NavLink
                  to="/profile"
                  role="menuitem"
                  className="nav-account-item"
                  onClick={() => {
                    setIsAccountMenuOpen(false);
                    setIsMenuOpen(false);
                  }}
                >
                  Profile
                </NavLink>
                <NavLink
                  to="/following"
                  role="menuitem"
                  className="nav-account-item"
                  onClick={() => {
                    setIsAccountMenuOpen(false);
                    setIsMenuOpen(false);
                  }}
                >
                  Friends
                </NavLink>
                <NavLink
                  to="/friend-recommendations"
                  role="menuitem"
                  className="nav-account-item"
                  onClick={() => {
                    setIsAccountMenuOpen(false);
                    setIsMenuOpen(false);
                  }}
                >
                  Recommendations
                </NavLink>
                <NavLink
                  to="/settings"
                  role="menuitem"
                  className="nav-account-item"
                  onClick={() => {
                    setIsAccountMenuOpen(false);
                    setIsMenuOpen(false);
                  }}
                >
                  Settings
                </NavLink>
                <NavLink
                  to="/connect"
                  role="menuitem"
                  className="nav-account-item"
                  onClick={() => {
                    setIsAccountMenuOpen(false);
                    setIsMenuOpen(false);
                  }}
                >
                  Connect
                </NavLink>
                {session?.accessToken && (
                  <button
                    type="button"
                    role="menuitem"
                    className="nav-account-item nav-account-signout"
                    onClick={() => {
                      clearSession();
                      setIsAccountMenuOpen(false);
                      setIsMenuOpen(false);
                      navigate("/connect");
                    }}
                  >
                    Sign out
                  </button>
                )}
              </div>
            )}
          </div>

          <NavLink
            to="/connect"
            className={iconLinkClassName}
            aria-label="Connect"
            title="Connect"
            onClick={() => setIsMenuOpen(false)}
          >
            <LinkPlugIcon />
          </NavLink>
          {session?.accessToken && (
            <NavLink
              to="/settings?tab=notifications"
              className={iconLinkClassName}
              aria-label={bellAriaLabel}
              title="Notifications"
              onClick={() => setIsMenuOpen(false)}
            >
              <span style={{ position: "relative", display: "inline-flex", alignItems: "center" }}>
                <BellIcon />
                {unreadCount > 0 && (
                  <span
                    style={{
                      position: "absolute",
                      top: "-6px",
                      right: "-8px",
                      backgroundColor: "var(--color-danger, #ef4444)",
                      color: "var(--color-on-accent, #ffffff)",
                      borderRadius: "9999px",
                      padding: "1px 5px",
                      fontSize: "10px",
                      fontWeight: "bold",
                      lineHeight: 1.2,
                    }}
                  >
                    {unreadCount}
                  </span>
                )}
              </span>
            </NavLink>
          )}
        </div>

        <button
          type="button"
          className="nav-menu-toggle"
          aria-label="Toggle navigation menu"
          aria-expanded={isMenuOpen}
          aria-controls="primary-navigation"
          onClick={() => setIsMenuOpen((open) => !open)}
        >
          Menu
        </button>
      </nav>
    </header>
  );
}
