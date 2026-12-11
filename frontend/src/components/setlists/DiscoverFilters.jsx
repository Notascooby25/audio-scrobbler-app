import { useEffect, useId, useRef, useState } from "react";

const SCOPES = [
  { id: "my_artists", label: "My Artists" },
  { id: "local", label: "Local Radar" },
  { id: "national", label: "National" },
  { id: "interested", label: "Interested" },
];

const DATE_WINDOWS = [
  { id: "all", label: "Any time" },
  { id: "weekend", label: "This weekend" },
  { id: "7d", label: "Next 7 days" },
  { id: "30d", label: "Next 30 days" },
];

function buildMonthOptions() {
  const options = [];
  const now = new Date();
  for (let i = 0; i < 12; i += 1) {
    const d = new Date(now.getFullYear(), now.getMonth() + i, 1);
    const yyyy = d.getFullYear();
    const mm = String(d.getMonth() + 1).padStart(2, "0");
    const label = d.toLocaleDateString("en-GB", { month: "long", year: "numeric" });
    options.push({ id: `${yyyy}-${mm}`, label });
  }
  return options;
}

const SCALES = [
  { id: "all", label: "All" },
  { id: "major", label: "Major" },
  { id: "grassroots", label: "Grassroots" },
];

/** 'Warwick, United Kingdom' reads better as 'Warwick' in a sentence. */
export function shortCity(name) {
  return String(name || "")
    .split(",")[0]
    .trim();
}

export function countryName(code) {
  try {
    return new Intl.DisplayNames(["en"], { type: "region" }).of(code) || code;
  } catch {
    return code;
  }
}



function SwitchRow({ label, checked, onChange }) {
  return (
    <label className="sfm-switch-row">
      <span className="sfm-switch-label">{label}</span>
      <input
        type="checkbox"
        role="switch"
        className="sfm-switch-input"
        checked={Boolean(checked)}
        aria-checked={Boolean(checked)}
        onChange={(event) => onChange(event.target.checked)}
      />
    </label>
  );
}

function SlidersIcon() {
  return (
    <svg
      className="sfm-discover-sliders-icon"
      width="15"
      height="15"
      viewBox="0 0 16 16"
      fill="none"
      aria-hidden="true"
    >
      <path
        d="M2 4h12M2 8h12M2 12h12"
        stroke="currentColor"
        strokeWidth="1.4"
        strokeLinecap="round"
      />
      <circle cx="5.5" cy="4" r="1.6" fill="currentColor" />
      <circle cx="10.5" cy="8" r="1.6" fill="currentColor" />
      <circle cx="6.5" cy="12" r="1.6" fill="currentColor" />
    </svg>
  );
}

function formatCityButtonLabel(selectedCities) {
  const list = selectedCities || [];
  if (list.length === 0) return "All UK";
  if (list.length <= 2) return list.join(", ");
  return `${list.length} selected`;
}

/** Compact Discover filter bar with scope switcher, Filters (N) popover, and collapsible city picker. */
export default function DiscoverFilters({
  scope,
  onScopeChange,
  homeCity,
  hasHomeCity,
  radiusInput,
  onRadiusInputChange,
  onRadiusCommit,
  onlyMyArtists,
  onOnlyMyArtistsChange,
  nationalOnlyMyArtists,
  onNationalOnlyMyArtistsChange,
  cities,
  selectedCities,
  onToggleCity,
  onClearCities,
  country,
  countries,
  onCountryChange,
  dateWindow,
  onDateWindowChange,
  onlyNew,
  onOnlyNewChange,
  onlyInterested,
  scale,
  onScaleChange,
  includeOpenMic,
  onIncludeOpenMicChange,
  includeCovers,
  onIncludeCoversChange,
  includeClassical,
  onIncludeClassicalChange,
  includeTributes,
  onIncludeTributesChange,
  activeFilterCount,
  onResetFilters,
  open,
  onToggleOpen,
  onClosePopover,
  isDirty,
  saving,
  saveMessage,
  onSaveDefaults,
  searchQuery = "",
  onSearchQueryChange,
  includeSeenLive = true,
  onIncludeSeenLiveChange,
  includeSpotifyFollowed = false,
  onIncludeSpotifyFollowedChange,
}) {
  const popoverId = useId();
  const citiesPanelId = useId();
  const popoverWrapRef = useRef(null);
  const citiesWrapRef = useRef(null);
  const [citiesOpen, setCitiesOpen] = useState(false);
  const selectedSet = new Set((selectedCities || []).map((c) => c.toLowerCase()));

  // Close the Filters popover on Escape or outside click.
  useEffect(() => {
    if (!open) return undefined;
    const handlePointerDown = (event) => {
      if (popoverWrapRef.current && !popoverWrapRef.current.contains(event.target)) {
        onClosePopover?.();
      }
    };
    const handleKeyDown = (event) => {
      if (event.key === "Escape") onClosePopover?.();
    };
    document.addEventListener("mousedown", handlePointerDown);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("mousedown", handlePointerDown);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [open, onClosePopover]);

  // Close the National UK cities panel on Escape, outside click, or scope change.
  useEffect(() => {
    if (scope !== "national") setCitiesOpen(false);
  }, [scope]);

  useEffect(() => {
    if (!citiesOpen) return undefined;
    const handlePointerDown = (event) => {
      if (citiesWrapRef.current && !citiesWrapRef.current.contains(event.target)) {
        setCitiesOpen(false);
      }
    };
    const handleKeyDown = (event) => {
      if (event.key === "Escape") setCitiesOpen(false);
    };
    document.addEventListener("mousedown", handlePointerDown);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("mousedown", handlePointerDown);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [citiesOpen]);

  return (
    <section className="sfm-discover-filters" aria-label="Discover filters">
      <div className="sfm-discover-filters-head">
        <div className="sfm-discover-search-wrap">
          <input
            type="search"
            className="sfm-discover-search-input"
            value={searchQuery}
            onChange={(event) => onSearchQueryChange?.(event.target.value)}
            placeholder="Search artist, venue, or city..."
            aria-label="Search potential gigs"
          />
        </div>

        <div className="sfm-segmented" role="group" aria-label="Where to look">
          {SCOPES.map((item) => (
            <button
              key={item.id}
              type="button"
              className={`sfm-segment sfm-btn-mixed ${scope === item.id ? "is-active" : ""}`}
              aria-pressed={scope === item.id}
              onClick={() => onScopeChange(item.id)}
            >
              {item.label}
            </button>
          ))}
        </div>

        <div className="sfm-discover-popover-wrap" ref={popoverWrapRef}>
          <button
            type="button"
            className={`sfm-discover-popover-trigger sfm-btn-mixed ${open ? "is-open" : ""} ${activeFilterCount > 0 ? "has-active" : ""}`}
            aria-expanded={open}
            aria-controls={popoverId}
            onClick={onToggleOpen}
          >
            <SlidersIcon />
            <span>Filters</span>
            {activeFilterCount > 0 && (
              <span
                className="sfm-discover-filter-badge"
                aria-label={`${activeFilterCount} active`}
              >
                {activeFilterCount}
              </span>
            )}
            <span className="sfm-discover-caret" aria-hidden="true">
              {open ? "▴" : "▾"}
            </span>
          </button>

          {open && (
            <div
              id={popoverId}
              className="sfm-discover-popover"
              role="region"
              aria-label="Gig filters"
            >
              <div className="sfm-discover-popover-group">
                <SwitchRow
                  label="New this week only"
                  checked={onlyNew}
                  onChange={onOnlyNewChange}
                />
                <SwitchRow
                  label="Include artists I've seen live"
                  checked={includeSeenLive}
                  onChange={onIncludeSeenLiveChange}
                />
                <SwitchRow
                  label="Include artists I follow on Spotify"
                  checked={includeSpotifyFollowed}
                  onChange={onIncludeSpotifyFollowedChange}
                />
              </div>

              <div className="sfm-discover-popover-divider" />

              <div className="sfm-discover-popover-scale">
                <span className="sfm-discover-popover-section-label">Venue scale</span>
                <div
                  className="sfm-segmented sfm-segmented-compact"
                  role="group"
                  aria-label="Venue scale"
                >
                  {SCALES.map((item) => (
                    <button
                      key={item.id}
                      type="button"
                      className={`sfm-segment sfm-btn-mixed ${scale === item.id ? "is-active" : ""}`}
                      aria-pressed={scale === item.id}
                      onClick={() => onScaleChange(item.id)}
                    >
                      {item.label}
                    </button>
                  ))}
                </div>
              </div>

              <div className="sfm-discover-popover-divider" />

              <div className="sfm-discover-popover-group">
                <span className="sfm-discover-popover-section-label">Within music</span>
                <SwitchRow
                  label="Include open mic and jam nights"
                  checked={includeOpenMic}
                  onChange={onIncludeOpenMicChange}
                />
                <SwitchRow
                  label="Include covers bands"
                  checked={includeCovers}
                  onChange={onIncludeCoversChange}
                />
                <SwitchRow
                  label="Include classical concerts"
                  checked={includeClassical}
                  onChange={onIncludeClassicalChange}
                />
                <SwitchRow
                  label="Include tribute acts"
                  checked={includeTributes}
                  onChange={onIncludeTributesChange}
                />
              </div>

              {activeFilterCount > 0 && (
                <>
                  <div className="sfm-discover-popover-divider" />
                  <div className="sfm-discover-popover-foot">
                    <button
                      type="button"
                      className="sfm-discover-reset-btn sfm-btn-mixed"
                      onClick={onResetFilters}
                    >
                      Reset filters
                    </button>
                  </div>
                </>
              )}
            </div>
          )}
        </div>
      </div>

      <div className="sfm-discover-context-bar">
        {onlyInterested ? (
          <p className="sfm-discover-context">Your shortlist, wherever the gigs are.</p>
        ) : scope === "local" ? (
          <div className="sfm-discover-context">
            {hasHomeCity ? (
              <span>
                Near <strong>{shortCity(homeCity)}</strong>, within
              </span>
            ) : (
              <span>No home city set, within</span>
            )}
            <label className="sfm-discover-radius">
              <span className="visually-hidden-accessible">Radius in miles</span>
              <input
                type="number"
                inputMode="numeric"
                min={1}
                max={100}
                value={radiusInput}
                onChange={(event) => onRadiusInputChange(event.target.value)}
                onBlur={onRadiusCommit}
                onKeyDown={(event) => {
                  if (event.key === "Enter") onRadiusCommit();
                }}
              />
              <span aria-hidden="true">miles</span>
            </label>
            <label className="sfm-discover-toggle">
              <input
                type="checkbox"
                checked={onlyMyArtists}
                onChange={(event) => onOnlyMyArtistsChange(event.target.checked)}
              />
              <span>Only gigs by my artists</span>
            </label>
          </div>
        ) : scope === "national" ? (
          <div className="sfm-discover-context" ref={citiesWrapRef}>
            <div className="sfm-discover-cities-wrap">
              <button
                type="button"
                className={`sfm-discover-cities-trigger sfm-btn-mixed ${citiesOpen ? "is-open" : ""} ${selectedCities?.length ? "has-active" : ""}`}
                aria-expanded={citiesOpen}
                aria-controls={citiesPanelId}
                onClick={() => setCitiesOpen((value) => !value)}
              >
                <span>UK cities:</span>
                <span className="sfm-discover-cities-value">
                  {formatCityButtonLabel(selectedCities)}
                </span>
                <span className="sfm-discover-caret" aria-hidden="true">
                  {citiesOpen ? "▴" : "▾"}
                </span>
              </button>

              {selectedCities?.length > 0 && (
                <button
                  type="button"
                  className="sfm-discover-clear-cities sfm-btn-mixed"
                  onClick={onClearCities}
                >
                  Clear cities
                </button>
              )}

              <label className="sfm-discover-toggle">
                <input
                  type="checkbox"
                  checked={nationalOnlyMyArtists}
                  onChange={(event) => onNationalOnlyMyArtistsChange(event.target.checked)}
                />
                <span>Only gigs by my artists</span>
              </label>
            </div>

            {citiesOpen && (
              <div id={citiesPanelId} className="sfm-discover-cities-panel">
                {(cities || []).length > 0 ? (
                  <div className="sfm-city-grid" role="group" aria-label="UK cities">
                    {(cities || []).map((city) => {
                      const checked = selectedSet.has(city.toLowerCase());
                      return (
                        <label
                          key={city}
                          className={`sfm-city-option ${checked ? "is-checked" : ""}`}
                        >
                          <input
                            type="checkbox"
                            checked={checked}
                            onChange={() => onToggleCity(city)}
                          />
                          <span>{city}</span>
                        </label>
                      );
                    })}
                  </div>
                ) : (
                  <p className="sfm-discover-context">
                    UK cities will appear here once gigs have synced.
                  </p>
                )}
              </div>
            )}
          </div>
        ) : (
          <div className="sfm-discover-context">
            <label className="sfm-discover-country">
              <span>Country</span>
              <select value={country} onChange={(event) => onCountryChange(event.target.value)}>
                <option value="">All countries</option>
                {(countries || []).map((code) => (
                  <option key={code} value={code}>
                    {countryName(code)}
                  </option>
                ))}
              </select>
            </label>
          </div>
        )}
      </div>

      <div className="sfm-discover-subbar">
        <div className="sfm-discover-filter-row">
          <label className="sfm-discover-filter-label" htmlFor="discover-when-select">
            When
          </label>
          <select
            id="discover-when-select"
            className="sfm-discover-select"
            value={dateWindow}
            onChange={(event) => onDateWindowChange(event.target.value)}
          >
            {DATE_WINDOWS.map((item) => (
              <option key={item.id} value={item.id}>
                {item.label}
              </option>
            ))}
            {buildMonthOptions().map((item) => (
              <option key={item.id} value={item.id}>
                {item.label}
              </option>
            ))}
          </select>
        </div>

        <div className="sfm-discover-utility-actions">
          {isDirty && (
            <button
              type="button"
              className="sfm-action sfm-btn-mixed"
              onClick={onSaveDefaults}
              disabled={saving}
            >
              {saving ? "Saving..." : "Save these as my default"}
            </button>
          )}
          {saveMessage && (
            <span className="sfm-discover-save-message" role="status">
              {saveMessage}
            </span>
          )}
        </div>
      </div>
    </section>
  );
}
