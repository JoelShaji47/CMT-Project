// The list of current applications: overview cards, a filter bar and the rows.
// Filtering is done by the server (GET /api/applications?...), so it is the same logic the
// backend tests check.
import { useEffect, useState } from "react";
import { getJSON } from "./api.js";
import { Avatar, Chips, DecisionBadge, ResultBadge, ReviewFlag } from "./badges.jsx";
import Icon from "./icons.jsx";

export const EMPTY_FILTERS = { q: "", area: "", rules: "", review: "", decision: "", channel: "" };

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
  const active = Object.values(filters).filter(Boolean).length;

  // Overview cards; clicking one applies that filter (clicking again removes it).
  const cards = [
    { label: "Current applications", value: counts.applications, icon: "inbox", tone: "indigo", apply: EMPTY_FILTERS },
    { label: "Not decided yet", value: counts.applications - counts.decided, icon: "clock", tone: "sky",
      apply: { ...EMPTY_FILTERS, decision: "none" } },
    { label: "Draft says: read the original", value: counts.needs_review, icon: "eye", tone: "amber",
      apply: { ...EMPTY_FILTERS, review: "yes" } },
    { label: "Decided", value: counts.decided, icon: "check", tone: "green", apply: null },
  ];
  const isApplied = (apply) => apply && JSON.stringify(apply) === JSON.stringify(filters);

  return (
    <section>
      <div className="page-head">
        <div>
          <h1>Applications</h1>
          <p className="muted">Open an application to read the draft and record your decision.</p>
        </div>
      </div>

      <div className="stats">
        {cards.map((card) => (
          <button key={card.label} type="button" disabled={!card.apply}
                  className={`stat tone-${card.tone}${isApplied(card.apply) && card.apply !== EMPTY_FILTERS ? " selected" : ""}`}
                  onClick={() => card.apply && setFilters(isApplied(card.apply) ? EMPTY_FILTERS : card.apply)}>
            <span className="stat-icon"><Icon name={card.icon} size={18} /></span>
            <span className="stat-value">{card.value}</span>
            <span className="stat-label">{card.label}</span>
          </button>
        ))}
      </div>

      <div className="card filter-card">
        <div className="search">
          <Icon name="search" />
          <input type="search" placeholder="Search by id, name, tag or summary…" value={filters.q} onChange={set("q")} />
        </div>
        <div className="filter-row">
          <select value={filters.area} onChange={set("area")} aria-label="Area">
            <option value="">All areas</option>
            {Object.entries(summary.areas).map(([id, name]) => <option key={id} value={id}>{name}</option>)}
          </select>
          <select value={filters.rules} onChange={set("rules")} aria-label="Rule results">
            <option value="">Any rule result</option>
            <option value="fail">Something failed</option>
            <option value="unclear">Something unclear (none failed)</option>
            <option value="pass">Everything passed</option>
          </select>
          <select value={filters.review} onChange={set("review")} aria-label="Needs a person">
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
          {active > 0 && (
            <button type="button" className="btn btn-ghost" onClick={() => setFilters(EMPTY_FILTERS)}>
              <Icon name="x" size={14} /> Clear {active} filter{active === 1 ? "" : "s"}
            </button>
          )}
        </div>
      </div>

      {error && <div className="banner banner-error"><Icon name="alert" /> {error}</div>}

      {rows && (
        <div className="card list-card">
          <div className="list-head">
            <span>{rows.length} of {counts.applications} applications</span>
          </div>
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
                  <th>Applicant</th><th>Areas</th><th>Rule checks</th><th>Draft</th><th>Decision</th><th aria-label="Open" />
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => {
                  const href = `#/app/${encodeURIComponent(row.application_id)}`;
                  return (
                    <tr key={row.application_id} onClick={() => { window.location.hash = href; }}>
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
                      <td><Chips items={row.requested_areas} /></td>
                      <td>
                        <ResultBadge result={row.rule_status} />
                        <div className="mini-counts">
                          <span className="n-pass" title="checks passed">{row.rule_counts.pass}</span>
                          <span className="n-fail" title="checks failed">{row.rule_counts.fail}</span>
                          <span className="n-unclear" title="checks unclear">{row.rule_counts.unclear}</span>
                        </div>
                      </td>
                      <td>
                        <div className="draft-cell">
                          <Chips items={row.tags} kind="chip-tag" />
                          {row.needs_review && <ReviewFlag />}
                        </div>
                      </td>
                      <td><DecisionBadge decision={row.decision} labels={summary.decisions} /></td>
                      <td className="chev"><Icon name="right" /></td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
        </div>
      )}
    </section>
  );
}
