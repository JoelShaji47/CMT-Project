// Lines that are not in the list, and why, so nothing disappears silently.
import { useEffect, useState } from "react";
import { getJSON } from "./api.js";

export default function Excluded() {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => { getJSON("/api/excluded").then(setData).catch((e) => setError(e.message)); }, []);
  if (error) return <p className="error">{error}</p>;
  if (!data) return <p className="muted">Loading…</p>;
  return (
    <section>
      <h2>Rejected lines ({data.rejected.length})</h2>
      <p className="muted">Lines of applications.jsonl that could not be used. They get no rule checks and no draft.</p>
      <table className="plain">
        <thead><tr><th>Line</th><th>Application</th><th>Reason</th></tr></thead>
        <tbody>
          {data.rejected.map((row) => (
            <tr key={row.line_number}>
              <td>{row.line_number}</td>
              <td>{row.application_id || <span className="muted">unreadable</span>}</td>
              <td>{row.reason}</td>
            </tr>
          ))}
        </tbody>
      </table>

      <h2>Superseded applications ({data.superseded.length})</h2>
      <p className="muted">Earlier submissions by someone who applied again. Only the latest one is reviewed.</p>
      <table className="plain">
        <thead><tr><th>Earlier application</th><th>Replaced by</th></tr></thead>
        <tbody>
          {data.superseded.map((row) => (
            <tr key={row.application_id}>
              <td>{row.application_id}</td>
              <td><a href={`#/app/${encodeURIComponent(row.replaced_by)}`}>{row.replaced_by}</a></td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
