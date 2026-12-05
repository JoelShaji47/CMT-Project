// Lines that are not in the list, and why, so nothing disappears silently.
import { useEffect, useState } from "react";
import { getJSON } from "./api.js";
import Icon from "./icons.jsx";

export default function Excluded() {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => { getJSON("/api/excluded").then(setData).catch((e) => setError(e.message)); }, []);
  if (error) return <div className="banner banner-error"><Icon name="alert" /> {error}</div>;
  if (!data) return <div className="card loading">Loading…</div>;
  return (
    <section>
      <div className="page-head">
        <div>
          <h1>Rejected &amp; superseded</h1>
          <p className="muted">Lines that are not in the review list, and why. Nothing is dropped silently.</p>
        </div>
      </div>

      <div className="card list-card">
        <div className="card-head padded">
          <h2><Icon name="x" /> Rejected lines <span className="count">{data.rejected.length}</span></h2>
          <span className="card-hint">Could not be used: no rule checks, no draft</span>
        </div>
        <table className="list static">
          <thead><tr><th>Line</th><th>Application</th><th>Reason</th></tr></thead>
          <tbody>
            {data.rejected.map((row) => (
              <tr key={row.line_number}>
                <td><span className="chip chip-mono">line {row.line_number}</span></td>
                <td>{row.application_id || <span className="muted">unreadable</span>}</td>
                <td>{row.reason}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="card list-card">
        <div className="card-head padded">
          <h2><Icon name="archive" /> Superseded applications <span className="count">{data.superseded.length}</span></h2>
          <span className="card-hint">Earlier submissions by someone who applied again; only the latest is reviewed</span>
        </div>
        <table className="list static">
          <thead><tr><th>Earlier application</th><th>Replaced by</th></tr></thead>
          <tbody>
            {data.superseded.map((row) => (
              <tr key={row.application_id}>
                <td><span className="chip chip-mono">{row.application_id}</span></td>
                <td>
                  <a href={`#/app/${encodeURIComponent(row.replaced_by)}`} className="link-arrow">
                    {row.replaced_by} <Icon name="right" size={14} />
                  </a>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
