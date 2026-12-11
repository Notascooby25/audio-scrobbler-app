import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import {
  attendDiscoveredGig,
  fetchDiscoveredGigs,
  saveGigDiscoverySettings,
  toggleDiscoveredGigInterest,
} from "../../api/setlists";
import DiscoverFilters, { countryName, shortCity } from "./DiscoverFilters";
import DiscoverKey from "./DiscoverKey";
import DiscoverSettingsModal from "./DiscoverSettingsModal";
import GigstampCredit from "./GigstampCredit";
import SetlistDateBadge from "./SetlistDateBadge";
import SkiddleCredit from "./SkiddleCredit";

const PAGE_SIZE = 20;
const RADIUS_DEBOUNCE_MS = 500;

function clampRadius(value) {
  return Math.max(1, Math.min(100, Math.round(Number(value)) || 1));
}

/** Older saved settings kept "newly announced" and "interested" in the date window. */
function splitLegacyWindow(savedWindow, savedFilters) {
  let dateWindow = savedWindow || "all";
  let onlyNew = Boolean(savedFilters.only_new);
  let onlyInterested = Boolean(savedFilters.only_interested);
  if (dateWindow === "newly_announced") {
    dateWindow = "all";
    onlyNew = true;
  } else if (dateWindow === "interested") {
    dateWindow = "all";
    onlyInterested = true;
  }
  return { dateWindow, onlyNew, onlyInterested };
}

function sameCitySelection(a, b) {
  const norm = (list) =>
    [
      ...new Set(
        (list || [])
          .map((city) =>
            String(city || "")
              .trim()
              .toLowerCase()
          )
          .filter(Boolean)
      ),
    ].sort();
  const left = norm(a);
  const right = norm(b);
  return left.length === right.length && left.every((city, idx) => city === right[idx]);
}

function formatCitiesPhrase(selectedCities) {
  const list = selectedCities || [];
  if (list.length === 0) return "across the UK";
  if (list.length === 1) return `in ${list[0]}`;
  if (list.length === 2) return `in ${list[0]} and ${list[1]}`;
  if (list.length === 3) return `in ${list[0]}, ${list[1]} and ${list[2]}`;
  return `across ${list.length} UK cities`;
}

function describeResults({
  count,
  scope,
  homeCity,
  hasHomeCity,
  radiusMiles,
  country,
  selectedCities,
  nationalOnlyMyArtists,
  onlyInterested,
}) {
  const noun = count === 1 ? "gig" : "gigs";
  if (onlyInterested) return `${count} ${noun} on your shortlist`;
  if (scope === "local") {
    return hasHomeCity
      ? `${count} ${noun} within ${radiusMiles} miles of ${shortCity(homeCity)}`
      : `${count} ${noun}`;
  }
  if (scope === "national") {
    const prefix = nationalOnlyMyArtists ? `${count} ${noun} by your artists` : `${count} ${noun}`;
    return `${prefix} ${formatCitiesPhrase(selectedCities)}`;
  }
  return country
    ? `${count} ${noun} by your artists in ${countryName(country)}`
    : `${count} ${noun} by your artists`;
}

const CATEGORY_BADGES = {
  tribute: "Tribute",
  covers: "Covers",
  open_mic: "Open mic",
  classical: "Classical",
};

export default function DiscoverGigsTab({ token, onOpenGig, onGigAdded }) {
  const [scope, setScope] = useState("my_artists");
  const [onlyMyArtists, setOnlyMyArtists] = useState(false);
  const [nationalOnlyMyArtists, setNationalOnlyMyArtists] = useState(false);
  const [selectedCities, setSelectedCities] = useState([]);
  const [radiusMiles, setRadiusMiles] = useState(10);
  const [radiusInput, setRadiusInput] = useState("10");
  const [dateWindow, setDateWindow] = useState("all");
  const [onlyNew, setOnlyNew] = useState(false);
  const [onlyInterested, setOnlyInterested] = useState(false);
  const [scale, setScale] = useState("all");
  const [includeOpenMic, setIncludeOpenMic] = useState(false);
  const [includeCovers, setIncludeCovers] = useState(false);
  const [includeClassical, setIncludeClassical] = useState(false);
  const [includeTributes, setIncludeTributes] = useState(false);
  const [country, setCountry] = useState("");
  const [searchQuery, setSearchQuery] = useState("");
  const [debouncedSearchQuery, setDebouncedSearchQuery] = useState("");
  const [includeSeenLive, setIncludeSeenLive] = useState(true);
  const [includeSpotifyFollowed, setIncludeSpotifyFollowed] = useState(false);
  const initializedFromPrefsRef = useRef(false);
  const userChangedFiltersRef = useRef(false);
  const skipNextFetchRef = useRef(false);
  const latestRequestRef = useRef(0);

  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [criteriaError, setCriteriaError] = useState("");
  const [savingDefaults, setSavingDefaults] = useState(false);
  const [saveMessage, setSaveMessage] = useState("");
  const [isCriteriaOpen, setIsCriteriaOpen] = useState(false);
  const [filtersOpen, setFiltersOpen] = useState(false);
  const [visibleCount, setVisibleCount] = useState(PAGE_SIZE);
  const [busyGigId, setBusyGigId] = useState(null);

  const loadGigs = useCallback(
    async (overrides = {}) => {
      if (!token) return;
      const requestId = ++latestRequestRef.current;
      setLoading(true);
      setError("");
      try {
        const isInit = initializedFromPrefsRef.current;
        const effectiveScope = overrides.scope ?? (isInit ? scope : undefined);
        const effectiveOnlyMyArtists =
          overrides.onlyMyArtists ??
          (isInit
            ? effectiveScope === "national"
              ? nationalOnlyMyArtists
              : onlyMyArtists
            : undefined);
        const effectiveCities =
          overrides.cities ??
          (isInit && effectiveScope === "national" ? selectedCities : undefined);
        const res = await fetchDiscoveredGigs({
          token,
          scope: effectiveScope,
          onlyMyArtists: effectiveOnlyMyArtists,
          radiusMiles: overrides.radiusMiles ?? (isInit ? radiusMiles : undefined),
          dateWindow: overrides.dateWindow ?? (isInit ? dateWindow : undefined),
          country: overrides.country ?? (isInit ? country : undefined),
          cities: effectiveCities,
          onlyNew: overrides.onlyNew ?? (isInit ? onlyNew : undefined),
          onlyInterested: overrides.onlyInterested ?? (isInit ? onlyInterested : undefined),
          scale: overrides.scale ?? (isInit ? scale : undefined),
          includeOpenMic: overrides.includeOpenMic ?? (isInit ? includeOpenMic : undefined),
          includeCovers: overrides.includeCovers ?? (isInit ? includeCovers : undefined),
          includeClassical: overrides.includeClassical ?? (isInit ? includeClassical : undefined),
          includeTributes: overrides.includeTributes ?? (isInit ? includeTributes : undefined),
          q: overrides.q ?? debouncedSearchQuery,
        });
        // A newer request has started since this one: its answer is the one to show.
        if (requestId !== latestRequestRef.current) return;
        setData(res);
        if (!isInit && res) {
          initializedFromPrefsRef.current = true;
          if (!userChangedFiltersRef.current) {
            const sf = res.saved_filters || {};
            const legacy = splitLegacyWindow(sf.date_window, sf);
            const nextScope = sf.scope || "my_artists";
            const nextOnlyMyArtists = Boolean(sf.local_only_my_artists);
            const nextNationalOnlyMyArtists = Boolean(sf.national_only_my_artists);
            const nextSelectedCities = Array.isArray(sf.national_cities) ? sf.national_cities : [];
            const nextRadius = res.saved_radius_miles || 10;
            const nextCountry = sf.country_code || "";
            const nextScale = sf.scale || "all";
            const nextIncludeOpenMic = Boolean(sf.include_open_mic);
            const nextIncludeCovers = Boolean(sf.include_covers);
            const nextIncludeClassical = Boolean(sf.include_classical);
            const nextIncludeTributes = Boolean(sf.include_tributes);
            if (
              nextScope !== scope ||
              nextOnlyMyArtists !== onlyMyArtists ||
              nextNationalOnlyMyArtists !== nationalOnlyMyArtists ||
              !sameCitySelection(nextSelectedCities, selectedCities) ||
              nextRadius !== radiusMiles ||
              legacy.dateWindow !== dateWindow ||
              legacy.onlyNew !== onlyNew ||
              legacy.onlyInterested !== onlyInterested ||
              nextScale !== scale ||
              nextIncludeOpenMic !== includeOpenMic ||
              nextIncludeCovers !== includeCovers ||
              nextIncludeClassical !== includeClassical ||
              nextIncludeTributes !== includeTributes ||
              nextCountry !== country
            ) {
              skipNextFetchRef.current = true;
              setScope(nextScope);
              setOnlyMyArtists(nextOnlyMyArtists);
              setNationalOnlyMyArtists(nextNationalOnlyMyArtists);
              setSelectedCities(nextSelectedCities);
              setRadiusMiles(nextRadius);
              setRadiusInput(String(nextRadius));
              setDateWindow(legacy.dateWindow);
              setOnlyNew(legacy.onlyNew);
              setOnlyInterested(legacy.onlyInterested);
              setScale(nextScale);
              setIncludeOpenMic(nextIncludeOpenMic);
              setIncludeCovers(nextIncludeCovers);
              setIncludeClassical(nextIncludeClassical);
              setIncludeTributes(nextIncludeTributes);
              setCountry(nextCountry);
              setIncludeSeenLive(sf.include_seen_live !== false);
              setIncludeSpotifyFollowed(Boolean(sf.include_spotify_followed));
            }
          }
        }
      } catch (err) {
        if (requestId !== latestRequestRef.current) return;
        setError(err.message || "Could not load discovered gigs.");
      } finally {
        if (requestId === latestRequestRef.current) setLoading(false);
      }
    },
    [
      token,
      scope,
      onlyMyArtists,
      nationalOnlyMyArtists,
      selectedCities,
      radiusMiles,
      dateWindow,
      country,
      onlyNew,
      onlyInterested,
      scale,
      includeOpenMic,
      includeCovers,
      includeClassical,
      includeTributes,
      debouncedSearchQuery,
    ]
  );

  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedSearchQuery(searchQuery);
    }, 300);
    return () => clearTimeout(timer);
  }, [searchQuery]);

  useEffect(() => {
    if (skipNextFetchRef.current) {
      skipNextFetchRef.current = false;
      return;
    }
    setVisibleCount(PAGE_SIZE);
    loadGigs();
  }, [loadGigs]);

  // Typing in the radius box waits for a pause, so each keystroke is not a new search.
  useEffect(() => {
    if (!initializedFromPrefsRef.current || radiusInput === "") return undefined;
    const next = clampRadius(radiusInput);
    if (next === radiusMiles) return undefined;
    const timer = setTimeout(() => setRadiusMiles(next), RADIUS_DEBOUNCE_MS);
    return () => clearTimeout(timer);
  }, [radiusInput, radiusMiles]);

  const commitRadius = () => {
    const next = clampRadius(radiusInput);
    setRadiusInput(String(next));
    setRadiusMiles(next);
  };

  const saved = data?.saved_filters || {};
  const savedLegacy = splitLegacyWindow(saved.date_window, saved);
  const isDirty =
    Boolean(data) &&
    initializedFromPrefsRef.current &&
    (scope !== (saved.scope || "my_artists") ||
      onlyMyArtists !== Boolean(saved.local_only_my_artists) ||
      nationalOnlyMyArtists !== Boolean(saved.national_only_my_artists) ||
      !sameCitySelection(selectedCities, saved.national_cities) ||
      dateWindow !== savedLegacy.dateWindow ||
      onlyNew !== savedLegacy.onlyNew ||
      onlyInterested !== savedLegacy.onlyInterested ||
      scale !== (saved.scale || "all") ||
      includeOpenMic !== Boolean(saved.include_open_mic) ||
      includeCovers !== Boolean(saved.include_covers) ||
      includeClassical !== Boolean(saved.include_classical) ||
      includeTributes !== Boolean(saved.include_tributes) ||
      country !== (saved.country_code || "") ||
      radiusMiles !== (data.saved_radius_miles || 10));

  const handleSaveDefaults = async () => {
    setSavingDefaults(true);
    setSaveMessage("");
    try {
      const merged = {
        ...saved,
        scope,
        local_only_my_artists: onlyMyArtists,
        national_only_my_artists: nationalOnlyMyArtists,
        national_cities: selectedCities,
        date_window: dateWindow,
        only_new: onlyNew,
        only_interested: onlyInterested,
        scale,
        include_open_mic: includeOpenMic,
        include_covers: includeCovers,
        include_classical: includeClassical,
        include_tributes: includeTributes,
        country_code: country,
      };
      const radius = clampRadius(radiusMiles);
      await saveGigDiscoverySettings({
        token,
        localGigRadiusMiles: radius,
        gigDiscoveryFilters: merged,
      });
      setData((prev) =>
        prev ? { ...prev, saved_filters: merged, saved_radius_miles: radius } : prev
      );
      setSaveMessage("Saved as your default");
      setTimeout(() => setSaveMessage(""), 2500);
    } catch (err) {
      setError(err.message || "Could not save defaults.");
    } finally {
      setSavingDefaults(false);
    }
  };

  const handleSaveCriteria = async (criteria) => {
    setSavingDefaults(true);
    setCriteriaError("");
    try {
      const merged = {
        ...saved,
        ...criteria,
      };
      await saveGigDiscoverySettings({
        token,
        gigDiscoveryFilters: merged,
      });
      setIsCriteriaOpen(false);
      await loadGigs();
    } catch (err) {
      setCriteriaError(err.message || "Could not save artist criteria.");
    } finally {
      setSavingDefaults(false);
    }
  };

  const handleToggleInterest = async (gig) => {
    setBusyGigId(gig.id);
    try {
      const res = await toggleDiscoveredGigInterest({
        token,
        gigId: gig.id,
        interested: !gig.is_interested,
      });
      setData((prev) =>
        prev
          ? {
              ...prev,
              items: prev.items.map((item) =>
                item.id === gig.id ? { ...item, is_interested: res.is_interested } : item
              ),
            }
          : prev
      );
    } catch (err) {
      setError(err.message || "Could not update interest.");
    } finally {
      setBusyGigId(null);
    }
  };

  const handleAttend = async (gig) => {
    setBusyGigId(gig.id);
    try {
      const res = await attendDiscoveredGig({ token, gigId: gig.id });
      setData((prev) =>
        prev
          ? {
              ...prev,
              items: prev.items.map((item) =>
                item.id === gig.id
                  ? { ...item, already_going: true, concert_id: res.concert_id }
                  : item
              ),
            }
          : prev
      );
      if (onGigAdded) onGigAdded();
    } catch (err) {
      setError(err.message || "Could not add gig to My Gigs.");
    } finally {
      setBusyGigId(null);
    }
  };

  if (data && !data.configured) {
    return (
      <div className="sfm-empty">
        <p>
          Gig discovery is turned off. Enable <code>GIGSTAMP_ENABLED=true</code> (major UK venues)
          or add a <code>SKIDDLE_API_KEY</code> / <code>TICKETMASTER_API_KEY</code> in your server
          environment to see upcoming and local gigs.
        </p>
      </div>
    );
  }

  const items = data?.items || [];
  const shownItems = items.slice(0, visibleCount);
  const needsHomeCity = scope === "local" && !onlyInterested && data && !data.has_home_city;
  const activeFilterCount =
    (onlyNew ? 1 : 0) +
    (onlyInterested ? 1 : 0) +
    (scale !== "all" ? 1 : 0) +
    (includeOpenMic ? 1 : 0) +
    (includeCovers ? 1 : 0) +
    (includeClassical ? 1 : 0) +
    (includeTributes ? 1 : 0);

  const userSet = (setter) => (value) => {
    userChangedFiltersRef.current = true;
    setter(value);
  };

  const handleResetFilters = () => {
    userChangedFiltersRef.current = true;
    setOnlyNew(false);
    setOnlyInterested(false);
    setScale("all");
    setIncludeOpenMic(false);
    setIncludeCovers(false);
    setIncludeClassical(false);
    setIncludeTributes(false);
  };

  const handleToggleCity = (city) => {
    userChangedFiltersRef.current = true;
    setSelectedCities((prev) => {
      const lower = city.toLowerCase();
      const exists = prev.some((item) => item.toLowerCase() === lower);
      if (exists) {
        return prev.filter((item) => item.toLowerCase() !== lower);
      }
      return [...prev, city].sort((a, b) => a.localeCompare(b));
    });
  };

  const handleClearCities = () => {
    userChangedFiltersRef.current = true;
    setSelectedCities([]);
  };

  return (
    <div className="sfm-discover">
      <DiscoverFilters
        searchQuery={searchQuery}
        onSearchQueryChange={(val) => {
          userChangedFiltersRef.current = true;
          setSearchQuery(val);
        }}
        includeSeenLive={includeSeenLive}
        onIncludeSeenLiveChange={async (val) => {
          setIncludeSeenLive(val);
          await saveGigDiscoverySettings(token, { gig_discovery_filters: { include_seen_live: val } });
          loadGigs();
        }}
        includeSpotifyFollowed={includeSpotifyFollowed}
        onIncludeSpotifyFollowedChange={async (val) => {
          setIncludeSpotifyFollowed(val);
          await saveGigDiscoverySettings(token, {
            gig_discovery_filters: { include_spotify_followed: val },
          });
          loadGigs();
        }}
        scope={scope}
        onScopeChange={userSet(setScope)}
        homeCity={data?.home_city}
        hasHomeCity={Boolean(data?.has_home_city)}
        radiusInput={radiusInput}
        onRadiusInputChange={setRadiusInput}
        onRadiusCommit={(val) => {
          userChangedFiltersRef.current = true;
          commitRadius(val);
        }}
        onlyMyArtists={onlyMyArtists}
        onOnlyMyArtistsChange={userSet(setOnlyMyArtists)}
        nationalOnlyMyArtists={nationalOnlyMyArtists}
        onNationalOnlyMyArtistsChange={userSet(setNationalOnlyMyArtists)}
        cities={data?.cities}
        selectedCities={selectedCities}
        onToggleCity={handleToggleCity}
        onClearCities={handleClearCities}
        country={country}
        countries={data?.countries}
        onCountryChange={userSet(setCountry)}
        dateWindow={dateWindow}
        onDateWindowChange={userSet(setDateWindow)}
        onlyNew={onlyNew}
        onOnlyNewChange={userSet(setOnlyNew)}
        onlyInterested={onlyInterested}
        onOnlyInterestedChange={userSet(setOnlyInterested)}
        scale={scale}
        onScaleChange={userSet(setScale)}
        includeOpenMic={includeOpenMic}
        onIncludeOpenMicChange={userSet(setIncludeOpenMic)}
        includeCovers={includeCovers}
        onIncludeCoversChange={userSet(setIncludeCovers)}
        includeClassical={includeClassical}
        onIncludeClassicalChange={userSet(setIncludeClassical)}
        includeTributes={includeTributes}
        onIncludeTributesChange={userSet(setIncludeTributes)}
        activeFilterCount={activeFilterCount}
        onResetFilters={handleResetFilters}
        open={filtersOpen}
        onToggleOpen={() => setFiltersOpen((value) => !value)}
        onClosePopover={() => setFiltersOpen(false)}
        isDirty={isDirty}
        saving={savingDefaults}
        saveMessage={saveMessage}
        onSaveDefaults={handleSaveDefaults}
        onOpenCriteria={() => setIsCriteriaOpen(true)}
      />

      {error && (
        <div className="sfm-error" role="alert">
          {error}
        </div>
      )}

      {needsHomeCity ? (
        <div className="sfm-empty">
          <p>
            Set your home city or postcode in <Link to="/settings">Settings → Home city</Link> to
            see local gigs within your {radiusMiles}-mile radius.
          </p>
        </div>
      ) : !data && loading ? (
        <div className="sfm-empty" role="status">
          Checking upcoming gigs...
        </div>
      ) : !data ? null : (
        <>
          <div className="sfm-discover-list-head">
            <p className="sfm-discover-count" role="status">
              {loading
                ? "Updating..."
                : describeResults({
                    count: items.length,
                    scope,
                    homeCity: data?.home_city,
                    hasHomeCity: Boolean(data?.has_home_city),
                    radiusMiles,
                    country,
                    selectedCities,
                    nationalOnlyMyArtists,
                    onlyInterested,
                  })}
            </p>
            <DiscoverKey />
          </div>

          {!items.length ? (
            <div className="sfm-empty">
              No upcoming gigs match these filters yet. Try a wider radius, choose{" "}
              <strong>Any time</strong>, or adjust your <strong>Filters</strong>.
            </div>
          ) : (
            <div className={`sfm-discover-list ${loading ? "is-loading" : ""}`} aria-busy={loading}>
              {shownItems.map((gig) => {
                const showArtist =
                  gig.artist_name &&
                  !gig.event_name.toLowerCase().includes(gig.artist_name.toLowerCase());
                const isGoing = Boolean(gig.already_going && gig.concert_id);
                const isGigstamp = gig.source === "gigstamp";
                const showGigstampCite = Boolean(
                  isGigstamp && gig.source_url && gig.source_url !== gig.ticket_url
                );
                const categoryBadge = CATEGORY_BADGES[gig.category] || null;
                const ticketLabel =
                  gig.source === "skiddle"
                    ? "View on Skiddle ↗"
                    : isGigstamp && gig.ticket_url === gig.source_url
                      ? "View on Gigstamp ↗"
                      : "Tickets ↗";
                return (
                  <article key={gig.id} className="sfm-discover-card">
                    <SetlistDateBadge date={gig.event_date} />
                    <div className="sfm-discover-body">
                      <div className="sfm-discover-title-row">
                        <strong className="sfm-discover-event">{gig.event_name}</strong>
                        {gig.is_newly_announced && (
                          <span className="sfm-badge sfm-badge-new">Newly announced</span>
                        )}
                        {gig.is_my_artist && !gig.is_possible_match && (
                          <span className="sfm-badge sfm-badge-artist">Your artist</span>
                        )}
                        {gig.is_possible_match && (
                          <span className="sfm-badge sfm-badge-possible">Check line-up</span>
                        )}
                        {gig.is_seen_live && <span className="sfm-badge">Seen live</span>}
                        {categoryBadge && <span className="sfm-badge">{categoryBadge}</span>}
                      </div>
                      <div className="sfm-discover-meta">
                        {showArtist && (
                          <>
                            <span>{gig.artist_name}</span>
                            <span aria-hidden="true">•</span>
                          </>
                        )}
                        <span>
                          {gig.venue_name}
                          {gig.city ? `, ${gig.city}` : ""}
                          {gig.country_code ? ` (${gig.country_code})` : ""}
                        </span>
                        {gig.distance_miles !== null && gig.distance_miles !== undefined && (
                          <>
                            <span aria-hidden="true">•</span>
                            <span>{gig.distance_miles} mi away</span>
                          </>
                        )}
                        {showGigstampCite && (
                          <>
                            <span aria-hidden="true">•</span>
                            <a
                              href={gig.source_url}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="sfm-gigstamp-cite"
                            >
                              Gigstamp ↗
                            </a>
                          </>
                        )}
                      </div>
                    </div>
                    <div className="sfm-discover-card-actions">
                      {gig.ticket_url && (
                        <a
                          href={gig.ticket_url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="sfm-action sfm-btn-mixed"
                        >
                          {ticketLabel}
                        </a>
                      )}
                      {!isGoing && (
                        <button
                          type="button"
                          className={`sfm-action sfm-btn-mixed ${gig.is_interested ? "is-interested" : ""}`}
                          disabled={busyGigId === gig.id}
                          onClick={() => handleToggleInterest(gig)}
                        >
                          {gig.is_interested ? "★ Interested" : "I'm interested"}
                        </button>
                      )}
                      {isGoing ? (
                        <button
                          type="button"
                          className="sfm-action sfm-action-primary sfm-btn-mixed"
                          onClick={() => onOpenGig(gig.concert_id)}
                        >
                          ✓ Going
                        </button>
                      ) : (
                        <button
                          type="button"
                          className="sfm-action sfm-action-primary sfm-btn-mixed"
                          disabled={busyGigId === gig.id}
                          onClick={() => handleAttend(gig)}
                        >
                          + I&apos;m going
                        </button>
                      )}
                    </div>
                  </article>
                );
              })}
            </div>
          )}

          {items.length > shownItems.length && (
            <div className="sfm-discover-more">
              <button
                type="button"
                className="sfm-action sfm-btn-mixed"
                onClick={() => setVisibleCount((count) => count + PAGE_SIZE)}
              >
                Show {Math.min(PAGE_SIZE, items.length - shownItems.length)} more (
                {items.length - shownItems.length} left)
              </button>
            </div>
          )}
        </>
      )}

      {items.some((gig) => gig.source === "skiddle") && <SkiddleCredit />}
      {items.some((gig) => gig.source === "gigstamp") && <GigstampCredit />}

      <DiscoverSettingsModal
        isOpen={isCriteriaOpen}
        onClose={() => {
          setCriteriaError("");
          setIsCriteriaOpen(false);
        }}
        initialFilters={data?.saved_filters}
        onSave={handleSaveCriteria}
        isSaving={savingDefaults}
        errorMessage={criteriaError}
      />
    </div>
  );
}
