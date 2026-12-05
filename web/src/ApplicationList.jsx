// The list of current applications with a filter bar.
// Filtering is done by the server (GET /api/applications?...), so it is the same logic the
// backend tests check.
import { useEffect, useState } from "react";
import { getJSON } from "./api.js";
import { DecisionBadge, ResultBadge } from "./badges.jsx";

export const EMPTY_FILTERS = { q: "", area: "", rules: "", review: "", decision: "", channel: "" };

export default function ApplicationList({ summary, filters, setFilters }) {
  const [rows, setRows] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    const params = new URLSearchParams();
    for (const [key, value] of Object.entries(filters)) if (value) params.set(key, value);
    // Wait 250 ms after the last keystroke before asking the server.
    const timer = setTimeout(() => {
      getJSON(`/api/applications?${params}`)
        .then((data) => { setRows(data); setError(""); })
        .catch((e) => setError(e.message));
    }, 250);
    return () => clearTimeout(timer);
  }, [filters]);

  const set = (key) => (event) => setFilters({ ...filters, [key]: event.target.value });
  const areaIds = Object.keys(summary.areas);

  return (
    <section>
      <div className="filters">
        <input type="search" placeholder="Search id, name, tags, summary" value={filters.q} onChange={set("q")} />
        <select value={filters.area} onChange={set("area")} aria-label="Area">
          <option value="">Any area</option>
          {areaIds.map((id) => <option key={id} value={id}>{summary.areas[id]} ({id})</option>)}
        </select>
        <select value={filters.rules} onChange={set("rules")} aria-label="Rule results">
          <option value="">Any rule result</option>
          <option value="fail">Something failed</option>
          <option value="unclear">Something unclear (none failed)</option>
          <option value="pass">Everything passed</option>
        </select>
        <select value={filters.review} onChange={set("review")} aria-label="Needs a person">
          <option value="">Needs a person: any</option>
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
        <button type="button" className="link" onClick={() => setFilters(EMPTY_FILTERS)}>Clear filters</button>
      </div>

      {error && <p className="error">{error}</p>}
      {rows && <p className="muted">{rows.length} application{rows.length === 1 ? "" : "s"}</p>}

      {rows && rows.length > 0 && (
        <table className="list">
          <thead>
            <tr>
              <th>Application</th><th>Name</th><th>Areas</th><th>Rules</th>
              <th>Needs a person?</th><th>Draft tags</th><th>Decision</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.application_id} onClick={() => { window.location.hash = `#/app/${encodeURIComponent(row.application_id)}`; }}>
                <td>
                  <a href={`#/app/${encodeURIComponent(row.application_id)}`}>{row.application_id}</a>
                  <div className="muted small">{row.channel}</div>
                </td>
                <td>{row.name || <span className="muted">unknown</span>}</td>
                <td>{row.requested_areas.join(", ")}</td>
                <td>
                  <ResultBadge result={row.rule_status} />
                  <div className="muted small">
                    {row.rule_counts.pass} pass · {row.rule_counts.fail} fail · {row.rule_counts.unclear} unclear
                  </div>
                </td>
                <td>{row.needs_review ? <span className="badge review">Read the original</span> : <span className="muted">no</span>}</td>
                <td>{row.tags.join(", ")}</td>
                <td><DecisionBadge decision={row.decision} labels={summary.decisions} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}
