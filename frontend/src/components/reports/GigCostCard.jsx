import { Link } from "react-router-dom";

function formatGBP(amount) {
  if (amount === null || amount === undefined) return "—";
  return `£${Number(amount).toFixed(2)}`;
}

export default function GigCostCard({ costs, loading }) {
  if (loading && !costs) {
    return (
      <div className="chart-panel">
        <div className="panel-header">
          <h2>Gig costs</h2>
        </div>
        <p className="notice" style={{ marginTop: "10px" }}>
          Loading gig cost summary…
        </p>
      </div>
    );
  }

  if (!costs || costs.total_gigs_count === 0) {
    return null;
  }

  return (
    <div className="chart-panel">
      <div
        className="panel-header"
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "baseline",
          marginBottom: "8px",
        }}
      >
        <h2>Gig costs</h2>
        <span style={{ fontSize: "12px", color: "var(--color-muted)" }}>Ticket spend</span>
      </div>
      <p className="chart-caption" style={{ marginBottom: "14px" }}>
        {costs.priced_gigs_count > 0
          ? `Across ${costs.priced_gigs_count} of ${costs.total_gigs_count} gigs with a price.`
          : "Add ticket prices to your gigs to track your live music spend."}
      </p>

      {costs.priced_gigs_count > 0 && (
        <div className="report-facts">
          <div className="report-fact-card">
            <strong>{formatGBP(costs.total_spend)}</strong>
            <span>Total spend</span>
            <span className="stat-comparison stat-comparison-neutral">
              {costs.priced_gigs_count} priced gig{costs.priced_gigs_count === 1 ? "" : "s"}
            </span>
          </div>

          <div className="report-fact-card">
            <strong>{formatGBP(costs.average_cost)}</strong>
            <span>Average per priced gig</span>
            {costs.free_gigs_count > 0 && (
              <span className="stat-comparison stat-comparison-neutral">
                Includes {costs.free_gigs_count} free gig{costs.free_gigs_count === 1 ? "" : "s"}
              </span>
            )}
          </div>

          {costs.cost_per_song !== null && (
            <div className="report-fact-card">
              <strong>{formatGBP(costs.cost_per_song)}</strong>
              <span>Cost per song heard</span>
            </div>
          )}

          {costs.most_expensive_gig && (
            <div className="report-fact-card">
              <strong>{formatGBP(costs.most_expensive_gig.ticket_price)}</strong>
              <span>Most expensive gig</span>
              <span className="stat-comparison stat-comparison-neutral">
                <Link to={`/gigs/${costs.most_expensive_gig.id}`}>
                  {costs.most_expensive_gig.artist_name}
                </Link>
              </span>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
