// The whole page: top bar, tabs, and which view is showing.
//
// The view is kept in the address bar after "#" (e.g. #/app/APP-20335), so the browser's
// back button works and a refresh stays on the same application. Filters and the order of
// the filtered list live here (not in the list), so they survive opening an application and
// the detail page can offer "previous / next" through the same list.
import { useEffect, useState } from "react";
import { getJSON } from "./api.js";
import ApplicationList, { EMPTY_FILTERS } from "./ApplicationList.jsx";
import ApplicationDetail from "./ApplicationDetail.jsx";
import Excluded from "./Excluded.jsx";
import Icon from "./icons.jsx";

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
  const [listIds, setListIds] = useState([]); // ids in the filtered list, in order
  const [error, setError] = useState("");

  useEffect(() => {
    const onHashChange = () => { setView(currentView()); window.scrollTo(0, 0); };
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
    <div className="app">
      <header className="topbar">
        <div className="topbar-inner">
          <a href="#/" className="brand">
            <span className="brand-mark">B</span>
            <span>
              <span className="brand-name">Brasswork</span>
              <span className="brand-sub">Application review</span>
            </span>
          </a>
          <nav className="nav">
            <a href="#/" className={view.name !== "excluded" ? "nav-link active" : "nav-link"}>
              <Icon name="inbox" /> Applications
              {counts && <span className="nav-count">{counts.applications}</span>}
            </a>
            <a href="#/excluded" className={view.name === "excluded" ? "nav-link active" : "nav-link"}>
              <Icon name="archive" /> Rejected &amp; superseded
              {counts && <span className="nav-count">{counts.rejected + counts.superseded}</span>}
            </a>
          </nav>
          <div className="topbar-right">
            <span className="run-chip" title="Drafts in this run were written by">
              <Icon name="sparkles" size={14} />
              {info.model || "offline drafter"}
            </span>
            <a className="btn btn-primary" href="/api/decisions.csv" download>
              <Icon name="download" /> Export decisions.csv
            </a>
          </div>
        </div>
      </header>

      <main className="container">
        {error && <div className="banner banner-error"><Icon name="alert" /> Could not reach the server: {error}</div>}
        {summary && !summary.originals_found && (
          <div className="banner banner-warn">
            <Icon name="alert" /> The original applications were not found, so names and the applicants' own
            text are missing. Restart with <code>--input &lt;data folder&gt;</code>.
          </div>
        )}

        {summary && view.name === "list" && (
          <ApplicationList summary={summary} filters={filters} setFilters={setFilters} onRows={setListIds} />
        )}
        {summary && view.name === "detail" && (
          <ApplicationDetail id={view.id} summary={summary} listIds={listIds} />
        )}
        {view.name === "excluded" && <Excluded />}

        <footer className="footer">
          The model drafts. A person decides.
          {info.as_of && <> · Rules judged as of {info.as_of}</>}
        </footer>
      </main>
    </div>
  );
}
