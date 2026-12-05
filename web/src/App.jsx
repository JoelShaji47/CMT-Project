// The whole page: header, tabs, and which view is showing.
//
// The view is kept in the address bar after "#" (e.g. #/app/APP-20335), so the browser's
// back button works and a refresh stays on the same application. Filters live here (not in
// the list) so they are still set when you come back from an application.
import { useEffect, useState } from "react";
import { getJSON } from "./api.js";
import ApplicationList, { EMPTY_FILTERS } from "./ApplicationList.jsx";
import ApplicationDetail from "./ApplicationDetail.jsx";
import Excluded from "./Excluded.jsx";

function currentView() {
  const hash = window.location.hash;
  if (hash.startsWith("#/app/")) return { name: "detail", id: decodeURIComponent(hash.slice(6)) };
  if (hash === "#/excluded") return { name: "excluded" };
  return { name: "list" };
}

export default function App() {
  const [view, setView] = useState(currentView());
  const [summary, setSummary] = useState(null);
  const [filters, setFilters] = useState(EMPTY_FILTERS);
  const [error, setError] = useState("");

  useEffect(() => {
    const onHashChange = () => setView(currentView());
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);

  // Reload the counts whenever the view changes (e.g. after recording a decision).
  useEffect(() => {
    getJSON("/api/summary").then(setSummary).catch((e) => setError(e.message));
  }, [view]);

  const counts = summary?.counts;
  const info = summary?.run_info ?? {};
  return (
    <div className="page">
      <header className="header">
        <div>
          <h1>Brasswork application review</h1>
          <p className="muted">
            The model drafts. A person decides.
            {info.as_of && <> · Rules judged as of {info.as_of}</>}
            {" · "}Drafts by {info.model ? <code>{info.model}</code> : "the offline drafter"}
          </p>
        </div>
        <a className="button" href="/api/decisions.csv" download>
          Export decisions.csv
        </a>
      </header>

      <nav className="tabs">
        <a href="#/" className={view.name !== "excluded" ? "tab active" : "tab"}>
          Applications {counts && `(${counts.decided} of ${counts.applications} decided)`}
        </a>
        <a href="#/excluded" className={view.name === "excluded" ? "tab active" : "tab"}>
          Rejected &amp; superseded {counts && `(${counts.rejected + counts.superseded})`}
        </a>
      </nav>

      {error && <p className="error">Could not reach the server: {error}</p>}
      {summary && !summary.originals_found && (
        <p className="warning">
          The original applications were not found, so names and the applicants' own text are
          missing. Restart with <code>--input &lt;data folder&gt;</code>.
        </p>
      )}

      {summary && view.name === "list" && (
        <ApplicationList summary={summary} filters={filters} setFilters={setFilters} />
      )}
      {summary && view.name === "detail" && <ApplicationDetail id={view.id} summary={summary} />}
      {view.name === "excluded" && <Excluded />}
    </div>
  );
}
