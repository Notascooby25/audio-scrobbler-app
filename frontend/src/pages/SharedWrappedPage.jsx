import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import WrappedStory from "../components/wrapped/WrappedStory";
import { fetchSharedWrapped } from "../api/wrapped";

export default function SharedWrappedPage() {
  const { token } = useParams();
  const navigate = useNavigate();
  const [state, setState] = useState({ status: "loading", snapshot: null, ownerName: null });

  useEffect(() => {
    if (!token) return undefined;
    let cancelled = false;
    setState({ status: "loading", snapshot: null, ownerName: null });
    fetchSharedWrapped({ shareToken: token })
      .then((detail) => {
        if (cancelled) return;
        setState({
          status: "ready",
          snapshot: detail.data,
          ownerName: detail.owner_name || null,
        });
      })
      .catch((error) => {
        if (!cancelled) {
          setState({
            status: error.status === 404 ? "missing" : "error",
            snapshot: null,
            ownerName: null,
          });
        }
      });
    return () => {
      cancelled = true;
    };
  }, [token]);

  if (state.status === "ready") {
    return (
      <WrappedStory
        snapshot={state.snapshot}
        ownerName={state.ownerName}
        onClose={() => navigate("/")}
      />
    );
  }

  return (
    <section className="page-section">
      <h1>Year in review</h1>
      {state.status === "loading" && <p>Loading…</p>}
      {state.status === "missing" && (
        <p>
          This shared Wrapped link isn&apos;t available anymore. <Link to="/">Go home</Link>
        </p>
      )}
      {state.status === "error" && (
        <p>
          Couldn&apos;t load it just now. <Link to="/">Go home</Link>
        </p>
      )}
    </section>
  );
}
