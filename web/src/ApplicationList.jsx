// The list of current applications: status tabs, a filter bar and the rows.
// Filtering is done by the server (GET /api/applications?...), so it is the same logic the
// backend tests check.
import { useEffect, useState } from "react";
import { getJSON } from "./api.js";
import { Avatar, Chips, DecisionBadge, ReviewFlag, StatusBadge } from "./badges.jsx";
import Icon from "./icons.jsx";

export const EMPTY_FILTERS = { q: "", area: "", status: "", review: "", decision: "", channel: "" };

// Tabs across the top, in the order staff would work through them.
const TABS = ["", "needs_induction", "unclear", "blocked", "ready"];

export default function ApplicationList({ summary, filters, setFilters, onRows }) {
  const [rows, setRows] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    const params = new URLSearchParams();
    for (const [key, value] of Object.entries(filters)) if (value) params.set(key, value);
    // Wait 250 ms after the last keystroke before asking the server.
    const timer = setTimeout(() => {
      getJSON(`/api/applications?${params}`)
        .then((data) => { setRows(data); setError(""); onRows(data.map((r) => r.application_id)); })
        .catch((e) => setError(e.message));
    }, 250);
    return () => clearTimeout(timer);
  }, [filters]); // eslint-disable-line react-hooks/exhaustive-deps

  const set = (key) => (event) => setFilters({ ...filters, [key]: event.target.value });
  const counts = summary.counts;
  // Filters other than the status tab and the search box, for the "Clear" button.
  const extra = ["area", "review", "decision", "channel"].filter((key) => filters[key]).length;

  return (
    <section>
      <div className="page-head">
        <div>
          <h1>Applications</h1>
          <p className="muted">Open an application to read the draft and record your decision.</p>
        </div>
        <div className="search">
          <Icon name="search" />
          <input type="search" placeholder="Search name, id, tag or summary…" value={filters.q}
                 onChange={set("q")} aria-label="Search" />
        </div>
      </div>

      <div className="tabs" role="tablist" aria-label="Rule status">
        {TABS.map((key) => (
          <button key={key || "all"} type="button" role="tab" aria-selected={filters.status === key}
                  className={`tab${filters.status === key ? " active" : ""}`}
                  onClick={() => setFilters({ ...filters, status: key })}>
            {key && <span className={`dot dot-${key}`} />}
            {key ? summary.statuses[key] : "All"}
            <span className="tab-count">{key ? summary.status_counts[key] : counts.applications}</span>
          </button>
        ))}
      </div>

      <div className="filter-row">
        <Icon name="filter" size={14} className="muted" />
        <select value={filters.area} onChange={set("area")} aria-label="Area">
          <option value="">All areas</option>
          {Object.entries(summary.areas).map(([id, name]) => <option key={id} value={id}>{name}</option>)}
        </select>
        <select value={filters.review} onChange={set("review")} aria-label="Read the original">
          <option value="">Read original: any</option>
          <option value="yes">Draft says: read the original</option>
          <option value="no">Draft says: no need</option>
        </select>
        <select value={filters.decision} onChange={set("decision")} aria-label="Decision">
          <option value="">Any decision</option>
          <option value="none">Not decided yet</option>
          {Object.entries(summary.decisions).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
        </select>
        <select value={filters.channel} onChange={set("channel")} aria-label="Channel">
          <option value="">Web and paper</option>
          <option value="web">Web</option>
          <option value="paper">Paper</option>
        </select>
        {extra > 0 && (
          <button type="button" className="btn btn-ghost btn-sm"
                  onClick={() => setFilters({ ...EMPTY_FILTERS, q: filters.q, status: filters.status })}>
            <Icon name="x" size={13} /> Clear {extra} filter{extra === 1 ? "" : "s"}
          </button>
        )}
      </div>

      {error && <div className="banner banner-error"><Icon name="alert" /> {error}</div>}
      {!rows && !error && <SkeletonList />}

      {rows && (
        <div className="card list-card">
          {rows.length === 0 ? (
            <div className="empty">
              <Icon name="search" size={28} />
              <p>No applications match these filters.</p>
              <button type="button" className="btn btn-secondary" onClick={() => setFilters(EMPTY_FILTERS)}>Clear filters</button>
            </div>
          ) : (
            <table className="list">
              <thead>
                <tr>
                  <th>Applicant</th><th>Areas</th><th>Status</th><th>Draft tags</th><th>Decision</th>
                  <th aria-label="Open" />
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => <Row key={row.application_id} row={row} summary={summary} />)}
              </tbody>
            </table>
          )}
          <div className="list-foot">Showing {rows.length} of {counts.applications} applications</div>
        </div>
      )}
    </section>
  );
}

function Row({ row, summary }) {
  const href = `#/app/${encodeURIComponent(row.application_id)}`;
  // Areas that are blocked although the application as a whole is not (e.g. an unknown area).
  const blocked = Object.values(row.area_status).filter((s) => s === "blocked").length;
  return (
    <tr onClick={() => { window.location.hash = href; }}>
      <td>
        <div className="person">
          <Avatar name={row.name || row.application_id} />
          <div>
            <a href={href} className="person-name" onClick={(e) => e.stopPropagation()}>
              {row.name || "Unknown applicant"}
            </a>
            <div className="person-sub">{row.application_id} · {row.channel || "—"}</div>
          </div>
        </div>
      </td>
      <td>
        <span className="chips">
          {row.requested_areas.map((areaId) => {
            const status = row.area_status[areaId] ?? "none";
            return (
              <span key={areaId} className="chip chip-area"
                    title={`${summary.areas[areaId] ?? "Unknown area"}: ${summary.statuses[status] ?? status}`}>
                <span className={`dot dot-${status}`} />{areaId}
              </span>
            );
          })}
        </span>
      </td>
      <td>
        <StatusBadge status={row.status} labels={summary.statuses} />
        {blocked > 0 && row.status !== "blocked" && (
          <div className="cell-note">{blocked} area{blocked === 1 ? "" : "s"} blocked</div>
        )}
      </td>
      <td>
        <div className="draft-cell">
          <Chips items={row.tags} kind="chip-tag" max={2} />
          {row.needs_review && <ReviewFlag />}
        </div>
      </td>
      <td><DecisionBadge decision={row.decision} labels={summary.decisions} /></td>
      <td className="chev"><Icon name="right" /></td>
    </tr>
  );
}

// Grey placeholder rows while the list loads.
function SkeletonList() {
  return (
    <div className="card list-card" aria-busy="true">
      {Array.from({ length: 6 }, (_, i) => (
        <div key={i} className="skeleton-row">
          <span className="skeleton skeleton-circle" />
          <span className="skeleton" style={{ width: "28%" }} />
          <span className="skeleton" style={{ width: "14%" }} />
          <span className="skeleton" style={{ width: "18%" }} />
        </div>
      ))}
    </div>
  );
}
