/**
 * Credit requested by Gigstamp's developer terms (https://www.gigstamp.co.uk/developers):
 * cite Gigstamp alongside its listings and remind listeners to confirm times and prices
 * with the venue or ticket seller.
 */
export default function GigstampCredit() {
  return (
    <div className="sfm-gigstamp-credit">
      <span className="sfm-gigstamp-lead">
        Mainstream UK gig listings from{" "}
        <a
          className="sfm-gigstamp-link"
          href="https://www.gigstamp.co.uk/"
          target="_blank"
          rel="noopener noreferrer"
        >
          Gigstamp
        </a>
        .
      </span>
      <span className="sfm-gigstamp-note">
        Always confirm dates, times and prices with the venue or ticket seller.
      </span>
    </div>
  );
}
