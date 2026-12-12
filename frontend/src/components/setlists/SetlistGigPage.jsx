import { useEffect, useState } from "react";
import { Link, useLocation, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { readSession } from "../../session";
import { fetchUserProfile } from "../../api";
import {
  addFriendsGig,
  alreadyLoggedInfo,
  deleteAttendance,
  fetchAttendance,
  fetchSetlistDetail,
  refreshConcertSetlist,
  updateConcertNotes,
} from "../../api/setlists";
import DeleteGigConfirmModal from "./DeleteGigConfirmModal";
import EditGigModal from "./EditGigModal";
import GigCompanions from "./GigCompanions";
import GigBill from "./GigBill";
import SetlistAttribution from "./SetlistAttribution";
import SetlistDateBadge, { isFutureDate, parseDateParts } from "./SetlistDateBadge";
import SetlistSongs from "./SetlistSongs";
import { processSetlistSets, safeExternalUrl, setlistAsText } from "./setlistUiUtils";

function NotesEditor({ gig, token, onSaved }) {
  const [isEditing, setIsEditing] = useState(false);
  const [draft, setDraft] = useState(gig.notes || "");
  const [isSaving, setIsSaving] = useState(false);
  const [message, setMessage] = useState("");

  const save = async () => {
    setIsSaving(true);
    setMessage("");
    try {
      const notes = draft.trim() || null;
      await updateConcertNotes({ token, concertId: gig.id, notes });
      onSaved(notes);
      setIsEditing(false);
      setMessage("Note saved.");
    } catch (err) {
      setMessage(`Failed to save: ${err.message}`);
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <section className="sfm-gig-section">
      <div className="sfm-gig-section-head">
        <h2>My notes</h2>
        {!isEditing && (
          <button
            type="button"
            className="sfm-link"
            onClick={() => {
              setDraft(gig.notes || "");
              setIsEditing(true);
              setMessage("");
            }}
          >
            {gig.notes ? "Edit note" : "+ Add note"}
          </button>
        )}
      </div>
      {isEditing ? (
        <div className="sfm-notes-form">
          <textarea
            aria-label="Gig notes"
            placeholder="Record your memories (who you went with, support act highlights, favourite encore)..."
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            maxLength={2000}
            disabled={isSaving}
            rows={4}
          />
          <div className="sfm-notes-actions">
            <span className="sfm-gig-meta">{draft.length}/2000</span>
            <button
              type="button"
              className="sfm-link is-muted"
              onClick={() => setIsEditing(false)}
              disabled={isSaving}
            >
              Cancel
            </button>
            <button type="button" onClick={save} disabled={isSaving}>
              {isSaving ? "Saving..." : "Save note"}
            </button>
          </div>
        </div>
      ) : gig.notes ? (
        <p className="sfm-notes-text">{gig.notes}</p>
      ) : (
        <p className="sfm-gig-meta">No notes yet.</p>
      )}
      {message && (
        <p className="sfm-gig-meta" role="status">
          {message}
        </p>
      )}
    </section>
  );
}

export default function SetlistGigPage() {
  const { concertId } = useParams();
  const navigate = useNavigate();
  const location = useLocation();
  const session = readSession();
  const token = session?.accessToken;
  // ?userId= is a followed person's gig, shown read-only
  const [searchParams] = useSearchParams();
  const routeUserId = searchParams.get("userId");
  const viewUserId =
    routeUserId && Number(routeUserId) !== session?.userId ? Number(routeUserId) : undefined;
  const isViewing = viewUserId !== undefined;
  const [owner, setOwner] = useState(null);
  const [isAdding, setIsAdding] = useState(false);
  // The gig on your own account after "I was there too" (new or already logged)
  const [ownCopyId, setOwnCopyId] = useState(null);

  const [gig, setGig] = useState(null);
  const [setlistData, setSetlistData] = useState(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState("");
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [isDeleteOpen, setIsDeleteOpen] = useState(false);
  const [isDeleting, setIsDeleting] = useState(false);
  const [isEditOpen, setIsEditOpen] = useState(false);
  const [actionMessage, setActionMessage] = useState("");

  // Arriving from inside the app, Back returns to the exact list state (tab, page,
  // expanded row); a direct visit has no in-app history, so fall back to My Gigs.
  const goBack = () => {
    if (location.key !== "default") navigate(-1);
    else navigate(isViewing ? `/gigs?userId=${viewUserId}` : "/gigs");
  };

  useEffect(() => {
    setOwner(null);
    if (!token || !isViewing) return;
    fetchUserProfile({ token, userId: viewUserId })
      .then(setOwner)
      .catch(() => {});
  }, [token, viewUserId]);

  useEffect(() => {
    if (!token) return undefined;
    let isMounted = true;
    setIsLoading(true);
    setError("");
    setOwnCopyId(null);
    fetchAttendance({ token, concertId, userId: viewUserId })
      .then(async (data) => {
        if (!isMounted) return;
        setGig(data);
        const isManual = data.setlist_id?.startsWith("manual-");
        if (data.raw_data?.sets || isManual || isFutureDate(data.event_date)) {
          setSetlistData(data.raw_data);
          return;
        }
        // Older imports may lack stored songs; fall back to the cached setlist lookup
        const detail = await fetchSetlistDetail({ token, setlistId: data.setlist_id }).catch(
          () => null
        );
        if (isMounted) setSetlistData(detail);
      })
      .catch((err) => {
        if (isMounted) setError(err?.message || "Couldn't load this gig.");
      })
      .finally(() => {
        if (isMounted) setIsLoading(false);
      });
    return () => {
      isMounted = false;
    };
  }, [concertId, token, viewUserId]);

  const backLink = (
    <button type="button" className="sfm-link sfm-back" onClick={goBack}>
      &larr; Back
    </button>
  );

  if (!token) {
    return (
      <div className="sfm-page">
        {backLink}
        <p className="sfm-empty">Sign in to see your gigs.</p>
      </div>
    );
  }

  if (isLoading || !gig) {
    return (
      <div className="sfm-page">
        {backLink}
        <p className="sfm-empty">{error || "Loading gig..."}</p>
      </div>
    );
  }

  const isManual = gig.setlist_id?.startsWith("manual-");
  const isUpcoming = isFutureDate(gig.event_date);
  const sets = processSetlistSets(setlistData);
  const songCount = sets.reduce((acc, set) => acc + set.songs.filter((s) => !s.tape).length, 0);
  const setlistUrl = safeExternalUrl(gig.setlist_url) || safeExternalUrl(setlistData?.url);
  const { day, month, year } = parseDateParts(gig.event_date);

  const handleRefresh = async () => {
    setIsRefreshing(true);
    setActionMessage("");
    try {
      const updated = await refreshConcertSetlist({ token, concertId: gig.id });
      setGig(updated);
      setSetlistData(updated.raw_data);
      setActionMessage("Setlist refreshed from Setlist.fm.");
    } catch (err) {
      setActionMessage(`Couldn't refresh: ${err.message}`);
    } finally {
      setIsRefreshing(false);
    }
  };

  const handleDelete = async (id, includeSupportActs) => {
    setIsDeleting(true);
    try {
      await deleteAttendance({ token, concertId: id, includeSupportActs });
      setIsDeleteOpen(false);
      goBack();
    } catch (err) {
      setActionMessage(`Couldn't delete: ${err.message}`);
      setIsDeleting(false);
    }
  };

  const handleAddToMine = async () => {
    setIsAdding(true);
    setActionMessage("");
    try {
      const added = await addFriendsGig({ token, concertId: gig.id, userId: viewUserId });
      setOwnCopyId(added.id);
      setActionMessage("Added to your gigs.");
    } catch (err) {
      const info = alreadyLoggedInfo(err);
      if (info) {
        setOwnCopyId(info.existing.id);
        setActionMessage("You've already logged this gig.");
      } else {
        setActionMessage(`Couldn't add it: ${err.message}`);
      }
    } finally {
      setIsAdding(false);
    }
  };

  const handleCopy = () => {
    navigator.clipboard?.writeText(
      setlistAsText({
        artistName: gig.artist_name,
        venueName: gig.venue_name,
        eventDate: `${day} ${month} ${year}`,
        sets,
      })
    );
    setActionMessage("Setlist copied.");
  };

  return (
    <div className="sfm-page">
      {backLink}

      <header className="sfm-gig-header">
        <SetlistDateBadge date={gig.event_date} size="lg" />
        <div className="sfm-gig-heading">
          <h1>{gig.artist_name} Setlist</h1>
          {gig.festival_name && <p className="sfm-festival-name">{gig.festival_name}</p>}
          <p>
            at {[gig.venue_name, gig.city, gig.country].filter(Boolean).join(", ")}
            {isUpcoming && <span className="sfm-tag">Upcoming</span>}
            {gig.is_support_act && <span className="sfm-tag is-muted">Support act</span>}
            {gig.is_cover_band && <span className="sfm-tag is-muted">Cover band</span>}
          </p>
          {gig.tour_name && <p>Tour: {gig.tour_name}</p>}
          {!isViewing && gig.ticket_price !== null && gig.ticket_price !== undefined && (
            <p>Ticket price: £{Number(gig.ticket_price).toFixed(2)}</p>
          )}
          {isViewing && <p>From @{owner?.username || "..."}&apos;s gigs</p>}
        </div>
      </header>

      <div className="sfm-gig-actions">
        {isViewing && !ownCopyId && (
          <button type="button" className="sfm-link" onClick={handleAddToMine} disabled={isAdding}>
            {isAdding ? "Adding..." : "+ I was there too"}
          </button>
        )}
        {!isViewing && !isManual && (
          <button
            type="button"
            className="sfm-link"
            onClick={handleRefresh}
            disabled={isRefreshing}
          >
            {isRefreshing ? "Refreshing..." : "Refresh from Setlist.fm"}
          </button>
        )}
        {setlistUrl && (
          <a className="sfm-link" href={setlistUrl} target="_blank" rel="noopener noreferrer">
            View on Setlist.fm &#8599;
          </a>
        )}
        {songCount > 0 && (
          <button type="button" className="sfm-link" onClick={handleCopy}>
            Copy setlist
          </button>
        )}
        {!isViewing && (
          <>
            <button type="button" className="sfm-link" onClick={() => setIsEditOpen(true)}>
              Edit details
            </button>
            <button
              type="button"
              className="sfm-link is-danger"
              onClick={() => setIsDeleteOpen(true)}
            >
              Delete gig
            </button>
          </>
        )}
      </div>
      {actionMessage && (
        <p className="sfm-gig-meta" role="status">
          {actionMessage}
          {ownCopyId && (
            <>
              {" "}
              <Link className="sfm-link" to={`/gigs/${ownCopyId}`}>
                View your gig
              </Link>
            </>
          )}
        </p>
      )}

      <div className="sfm-gig-columns">
        <section className="sfm-gig-section sfm-setlist">
          <h2>Setlist{songCount > 0 ? ` (${songCount} songs)` : ""}</h2>
          {songCount === 0 ? (
            <p className="sfm-gig-meta">
              {isUpcoming
                ? "No setlist yet. Check back after the show."
                : "No songs recorded for this gig on Setlist.fm yet."}
            </p>
          ) : (
            <SetlistSongs sets={sets} />
          )}
          {setlistData?.info && <p className="sfm-gig-meta">{setlistData.info}</p>}
        </section>

        <div className="sfm-gig-side">
          {!isViewing && (
            <NotesEditor
              key={gig.id}
              gig={gig}
              token={token}
              onSaved={(notes) => setGig((prev) => ({ ...prev, notes }))}
            />
          )}
          {/* Re-keyed on the details so the bill reloads after an edit */}
          <GigBill
            key={`bill-${gig.id}-${gig.event_date}-${gig.venue_name}`}
            concertId={gig.id}
            token={token}
            viewUserId={viewUserId}
          />
          {!isViewing && <GigCompanions key={`with-${gig.id}`} concertId={gig.id} token={token} />}
        </div>
      </div>

      <SetlistAttribution />

      {isEditOpen && (
        <EditGigModal
          gig={gig}
          token={token}
          onClose={() => setIsEditOpen(false)}
          onSaved={(updated) => {
            setGig(updated);
            setIsEditOpen(false);
            setActionMessage("Gig details saved.");
          }}
        />
      )}

      <DeleteGigConfirmModal
        isOpen={isDeleteOpen}
        onClose={() => setIsDeleteOpen(false)}
        gig={gig}
        onConfirm={handleDelete}
        isDeleting={isDeleting}
      />
    </div>
  );
}
