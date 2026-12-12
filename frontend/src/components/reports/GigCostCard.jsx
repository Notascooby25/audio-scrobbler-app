import { Link } from "react-router-dom";

function formatGBP(amount) {
  if (amount === null || amount === undefined) return "—";
  return `£${Number(amount).toFixed(2)}`;
}

export default function GigCostCard({ costs, loading }) {
  if (loading && !costs) {
    return (
      <section className="reports-card">
        <div className="reports-card__head">
          <h3>Gig costs</h3>
        </div>
        <p className="reports-muted">Loading gig cost summary…</p>
      </section>
    );
  }

  if (!costs || costs.total_gigs_count === 0) {
    return null;
  }

  return (
    <section className="reports-card">
      <div className="reports-card__head">
        <div>
          <h3>Gig costs</h3>
          <p className="reports-muted">
            {costs.priced_gigs_count > 0
              ? `Across ${costs.priced_gigs_count} of ${costs.total_gigs_count} gigs with a price`
              : "Add ticket prices to your gigs to track your live music spend."}
          </p>
        </div>
      </div>

      {costs.priced_gigs_count > 0 && (
        <div className="gig-hero-stats" style={{ marginTop: "0.75rem" }}>
          <div className="gig-hero-stat">
            <span className="gig-hero-stat__value">{formatGBP(costs.total_spend)}</span>
            <span className="gig-hero-stat__label">Total spend</span>
          </div>
          <div className="gig-hero-stat">
            <span className="gig-hero-stat__value">{formatGBP(costs.average_cost)}</span>
            <span className="gig-hero-stat__label">Average per priced gig</span>
          </div>
          {costs.cost_per_song !== null && (
            <div className="gig-hero-stat">
              <span className="gig-hero-stat__value">{formatGBP(costs.cost_per_song)}</span>
              <span className="gig-hero-stat__label">Cost per song heard</span>
            </div>
          )}
          {costs.free_gigs_count > 0 && (
            <div className="gig-hero-stat">
              <span className="gig-hero-stat__value">{costs.free_gigs_count}</span>
              <span className="gig-hero-stat__label">Free gigs</span>
            </div>
          )}
          {costs.most_expensive_gig && (
            <div className="gig-hero-stat">
              <span className="gig-hero-stat__value">
                {formatGBP(costs.most_expensive_gig.ticket_price)}
              </span>
              <span className="gig-hero-stat__label">
                Most expensive:{" "}
                <Link to={`/gigs/${costs.most_expensive_gig.id}`}>
                  {costs.most_expensive_gig.artist_name}
                </Link>
              </span>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
