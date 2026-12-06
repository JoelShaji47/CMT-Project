// The whole page: a sidebar (brand, navigation, progress, export) and the main view.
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

  // Sidebar shortcut: show only the applications whose draft says "read the original".
  const showFlagged = () => { setFilters({ ...EMPTY_FILTERS, review: "yes" }); window.location.hash = "#/"; };

  return (
    <div className="layout">
      <Sidebar view={view} summary={summary} onFlagged={showFlagged} />

      <main className="main">
        {error && <div className="banner banner-error"><Icon name="alert" /> Could not reach the server: {error}</div>}
        {summary && !summary.originals_found && (
          <div className="banner banner-warn">
            <Icon name="alert" /> The original applications were not found, so names and the applicants' own
            text are missing. Restart with <code>--input &lt;data folder&gt;</code>.
          </div>
        )}
        {!summary && !error && <div className="card loading">Loading…</div>}

        {summary && view.name === "list" && (
          <ApplicationList summary={summary} filters={filters} setFilters={setFilters} onRows={setListIds} />
        )}
        {summary && view.name === "detail" && (
          <ApplicationDetail id={view.id} summary={summary} listIds={listIds} />
        )}
        {view.name === "excluded" && <Excluded />}

        <footer className="footer">The model drafts. A person decides.</footer>
      </main>
    </div>
  );
}

function Sidebar({ view, summary, onFlagged }) {
  const counts = summary?.counts;
  const info = summary?.run_info ?? {};
  const decided = counts?.decided ?? 0;
  const total = counts?.applications ?? 0;
  const percent = total ? Math.round((decided / total) * 100) : 0;
  return (
    <aside className="sidebar">
      <a href="#/" className="brand">
        <span className="brand-mark">B</span>
        <span>
          <span className="brand-name">Brasswork</span>
          <span className="brand-sub">Application review</span>
        </span>
      </a>

      <nav className="side-nav">
        <a href="#/" className={view.name !== "excluded" ? "side-link active" : "side-link"}>
          <Icon name="inbox" /> Applications
          {counts && <span className="side-count">{counts.applications}</span>}
        </a>
        <a href="#/excluded" className={view.name === "excluded" ? "side-link active" : "side-link"}>
          <Icon name="archive" /> Rejected &amp; superseded
          {counts && <span className="side-count">{counts.rejected + counts.superseded}</span>}
        </a>
      </nav>

      {counts && (
        <div className="side-block">
          <div className="side-label">Progress</div>
          <div className="progress-text"><b>{decided}</b> of {total} decided</div>
          <div className="progress" role="progressbar" aria-valuenow={percent} aria-valuemin={0} aria-valuemax={100}>
            {/* at least a sliver once anything is decided, so 1 of 205 is still visible */}
            <span style={{ width: `${decided ? Math.max(percent, 2) : 0}%` }} />
          </div>
          <button type="button" className="side-flag" onClick={onFlagged}>
            <Icon name="eye" size={14} /> {counts.needs_review} drafts say "read the original"
          </button>
        </div>
      )}

      <div className="side-bottom">
        <div className="side-meta">
          <div><Icon name="sparkles" size={13} /> Drafts by {info.model || "the offline drafter"}</div>
          {info.as_of && <div><Icon name="calendar" size={13} /> Rules judged as of {info.as_of}</div>}
        </div>
        <a className="btn btn-brass btn-block" href="/api/decisions.csv" download>
          <Icon name="download" /> Export decisions.csv
        </a>
      </div>
    </aside>
  );
}
