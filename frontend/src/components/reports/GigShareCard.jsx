const KM_TO_MILES = 0.621371;

export function getRoundTripDistance(totalDistanceKm, useMiles = true) {
  const oneWayKm = Number(totalDistanceKm) || 0;
  const roundTripKm = oneWayKm * 2;
  if (useMiles) {
    return {
      value: Math.round(roundTripKm * KM_TO_MILES),
      unit: "mi",
    };
  }
  return {
    value: Math.round(roundTripKm),
    unit: "km",
  };
}

export function getTopThreeArtists(liveArtists = []) {
  return [...liveArtists]
    .sort((a, b) => {
      const playsA = a.play_count ?? a.plays ?? a.scrobbles ?? 0;
      const playsB = b.play_count ?? b.plays ?? b.scrobbles ?? 0;
      if (playsB !== playsA) return playsB - playsA;
      return (b.count || 0) - (a.count || 0);
    })
    .slice(0, 3);
}

export default function GigShareCard({
  selectedYear = "all",
  totalGigs = 0,
  totalFestivals = 0,
  travelStats = null,
  liveArtists = [],
  surge = [],
  useMiles = true,
  enabledStats = {
    distance: true,
    topVenue: true,
    topArtists: true,
    liveSurge: true,
  },
}) {
  const periodLabel = selectedYear === "all" ? "All Time" : String(selectedYear);
  const roundTrip = getRoundTripDistance(travelStats?.total_distance_km, useMiles);
  const topVenue = travelStats?.venue_royalty?.[0] || null;
  const topArtists = getTopThreeArtists(liveArtists);
  const topSurge = surge?.[0] || null;

  return (
    <div className="share-card share-card-list gig-share-card">
      <div className="share-card-header">
        <div className="share-card-header-main">
          <span className="share-card-title">Gig Report</span>
          <span className="share-card-subtitle">{periodLabel}</span>
        </div>
        <div className="share-card-brand">Audio Scrobbler</div>
      </div>

      <div className="share-card-stats-banner">
        <div className="share-stat-col">
          <span className="share-stat-label">Gigs Logged</span>
          <div className="share-stat-val">
            <span>{totalGigs.toLocaleString()}</span>
            {totalFestivals > 0 && (
              <span className="share-stat-diff diff-up">
                {totalFestivals} festival{totalFestivals === 1 ? "" : "s"}
              </span>
            )}
          </div>
        </div>

        {enabledStats.distance && travelStats?.home_set && (
          <div className="share-stat-col">
            <span className="share-stat-label">Total Journey (There &amp; Back)</span>
            <div className="share-stat-val">
              <span>
                {roundTrip.value.toLocaleString()} {roundTrip.unit}
              </span>
            </div>
          </div>
        )}

        {enabledStats.topVenue && topVenue && (
          <div className="share-stat-col">
            <span className="share-stat-label">Top Venue</span>
            <div className="share-stat-val">
              <span>{topVenue.venue_name}</span>
              <span className="share-stat-diff">
                {topVenue.gig_count ?? topVenue.count ?? 0} gig
                {(topVenue.gig_count ?? topVenue.count ?? 0) === 1 ? "" : "s"}
              </span>
            </div>
          </div>
        )}
      </div>

      {enabledStats.topArtists && topArtists.length > 0 && (
        <div className="gig-share-section">
          <div className="share-stat-label" style={{ marginBottom: "8px" }}>
            Top 3 Artists
          </div>
          <ol className="library-rank-list">
            {topArtists.map((artist, index) => {
              const plays = artist.play_count ?? artist.plays ?? artist.scrobbles;
              const gigs = artist.count ?? artist.gig_count ?? 0;
              return (
                <li className="library-rank-row" key={artist.artist_name || index}>
                  <span className="library-rank-index">{index + 1}</span>
                  <div className="library-rank-text">
                    <span className="library-rank-primary">{artist.artist_name}</span>
                    <span className="library-rank-secondary">
                      {gigs} gig{gigs === 1 ? "" : "s"}
                      {plays != null ? ` · ${plays.toLocaleString()} plays` : ""}
                    </span>
                  </div>
                </li>
              );
            })}
          </ol>
        </div>
      )}

      {enabledStats.liveSurge && topSurge && (
        <div className="share-card-stats-banner" style={{ marginTop: "12px" }}>
          <div className="share-stat-col">
            <span className="share-stat-label">Live Surge</span>
            <div className="share-stat-val">
              <span>{topSurge.artist_name}</span>
              <span className="share-stat-diff diff-up">+{topSurge.change_percent}%</span>
            </div>
            <span className="share-card-subtitle">
              {topSurge.plays_before} → {topSurge.plays_after} plays · {topSurge.venue_name}
            </span>
          </div>
        </div>
      )}

      <div className="share-card-footer">Audio Scrobbler · Live Music Report</div>
    </div>
  );
}
