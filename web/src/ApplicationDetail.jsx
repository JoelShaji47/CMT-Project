// One application: what the person wrote, the rule results, the model's draft (read-only),
// and the staff decision with its history.
//
// Safety: applicant text is shown with {value}, which React always displays as plain text.
// So text like <script> or <img onerror=...> (lines 72 and 181 of the data) is shown, never run.
// This file never uses dangerouslySetInnerHTML.
import { useEffect, useState } from "react";
import { getJSON, postJSON } from "./api.js";
import { DecisionBadge, ResultBadge } from "./badges.jsx";

// Any value as display text. The data can have odd shapes (a number where text is expected,
// a list, null), so nothing here assumes the type.
function show(value) {
  if (value === null || value === undefined || value === "") return "—";
  if (typeof value === "string") return value;
  if (typeof value === "number" || typeof value === "boolean") return String(value);
  return JSON.stringify(value);
}

const asList = (value) => (Array.isArray(value) ? value : []);
const asObject = (value) => (value && typeof value === "object" && !Array.isArray(value) ? value : {});

export default function ApplicationDetail({ id, summary }) {
  const [detail, setDetail] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    setDetail(null);
    getJSON(`/api/applications/${encodeURIComponent(id)}`).then(setDetail).catch((e) => setError(e.message));
  }, [id]);

  if (error) return <p className="error">{error} <a href="#/">Back to the list</a></p>;
  if (!detail) return <p className="muted">Loading…</p>;

  return (
    <section>
      <p><a href="#/">← Back to the list</a></p>
      <h2>
        {detail.application_id}
        {detail.application && <> · {show(asObject(detail.application.applicant).name)}</>}
      </h2>
      <div className="columns">
        <div>
          <ApplicationPanel application={detail.application} replaced={detail.replaced} />
          <RulesPanel checks={detail.rule_checks} areas={detail.areas} />
        </div>
        <div>
          <DraftPanel draft={detail.draft} />
          <DecisionPanel detail={detail} labels={summary.decisions}
                         onSaved={(history) => setDetail({ ...detail, decisions: history, current_decision: history.at(-1) })} />
        </div>
      </div>
    </section>
  );
}

function Field({ label, children }) {
  return (
    <div className="field">
      <div className="label">{label}</div>
      <div>{children}</div>
    </div>
  );
}

function ApplicationPanel({ application, replaced }) {
  if (!application) {
    return (
      <div className="panel">
        <h3>Application</h3>
        <p className="muted">The original application was not found (input folder missing).</p>
      </div>
    );
  }
  const applicant = asObject(application.applicant);
  const guardian = application.guardian;
  const availability = asObject(application.availability);
  const emergency = asObject(application.emergency_contact);
  return (
    <div className="panel">
      <h3>Application <span className="muted small">(what the applicant wrote)</span></h3>
      <Field label="Name">{show(applicant.name)}</Field>
      <Field label="Contact">{show(applicant.email)} · {show(applicant.phone)}</Field>
      <Field label="Date of birth">
        {show(applicant.date_of_birth)}
        {applicant.stated_age !== undefined && <> (stated age {show(applicant.stated_age)})</>}
      </Field>
      <Field label="Guardian">
        {guardian && typeof guardian === "object" && !Array.isArray(guardian)
          ? Object.entries(guardian).map(([k, v]) => `${k}: ${show(v)}`).join(" · ")
          : show(guardian)}
      </Field>
      <Field label="Submitted">{show(application.submitted_at)} · {show(application.channel)}</Field>
      <Field label="Requested areas">{asList(application.requested_areas).map(show).join(", ") || "—"}</Field>
      <Field label="Experience"><p className="text">{show(application.experience)}</p></Field>
      <Field label="Project idea"><p className="text">{show(application.project_idea)}</p></Field>
      <Field label="Availability">
        <div>Time zone: {show(availability.timezone)}</div>
        <ul className="compact">
          {asList(availability.windows).map((w, i) => {
            const win = asObject(w);
            return <li key={i}>{show(win.day)} {show(win.from)}–{show(win.to)}</li>;
          })}
        </ul>
        {availability.notes && <p className="text">Notes: {show(availability.notes)}</p>}
      </Field>
      <Field label="Inductions done">
        {asList(application.inductions).length === 0 ? "none" : (
          <ul className="compact">
            {asList(application.inductions).map((ind, i) => (
              <li key={i}>{show(asObject(ind).induction)} on {show(asObject(ind).completed_on)}</li>
            ))}
          </ul>
        )}
      </Field>
      <Field label="Emergency contact">
        {show(emergency.name)} · {show(emergency.phone)} · {show(emergency.relationship)}
      </Field>
      {replaced.length > 0 && (
        <Field label="Replaces earlier">{replaced.join(", ")} (same person; this is their latest)</Field>
      )}
    </div>
  );
}

function RulesPanel({ checks, areas }) {
  // Group the rows by area, keeping the pipeline's order.
  const byArea = {};
  for (const check of checks) (byArea[check.area_id] ??= []).push(check);
  return (
    <div className="panel">
      <h3>Rule results <span className="muted small">(checked by code, not by the model)</span></h3>
      {checks.length === 0 && <p className="muted">No rule checks.</p>}
      {Object.entries(byArea).map(([areaId, rows]) => (
        <div key={areaId} className="area">
          <h4>{areas[areaId] ? `${areas[areaId]} (${areaId})` : areaId}</h4>
          <table className="plain">
            <tbody>
              {rows.map((row) => (
                <tr key={row.check}>
                  <td className="check">{row.check}</td>
                  <td><ResultBadge result={row.result} /></td>
                  <td>{row.detail}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ))}
    </div>
  );
}

function DraftPanel({ draft }) {
  const writer = draft.drafted_by === "llm" ? `language model ${draft.model}`
    : draft.drafted_by === "offline-fallback" ? "the offline drafter (the model failed for this one)"
    : "the offline drafter (no model)";
  return (
    <div className="panel draft">
      <div className="draft-label">AI DRAFT · a suggestion only, not a decision</div>
      <p className="muted small">Written by {writer}. Check it against the application.</p>

      {draft.needs_review && (
        <div className="review-box">
          <strong>Read the original text yourself.</strong>
          <ul className="compact">{asList(draft.review_reasons).map((r, i) => <li key={i}>{show(r)}</li>)}</ul>
        </div>
      )}
      <Field label="Summary"><p className="text">{show(draft.summary)}</p></Field>
      <Field label="Tags">{asList(draft.tags).join(", ") || "none"}</Field>
      <Field label="Suggested areas">
        {asList(draft.suggested_areas).length === 0 ? "none" : (
          <ul className="compact">
            {asList(draft.suggested_areas).map((s, i) => <li key={i}><b>{show(s.area_id)}</b>: {show(s.reason)}</li>)}
          </ul>
        )}
      </Field>
      <Field label="Evidence (exact quotes)">
        {asList(draft.evidence).length === 0 ? "none" : asList(draft.evidence).map((e, i) => (
          <blockquote key={i}><span className="muted small">{show(e.field)}:</span> “{show(e.quote)}”</blockquote>
        ))}
      </Field>
      <Field label="Questions for staff">
        {asList(draft.questions_for_staff).length === 0 ? "none" : (
          <ul className="compact">{asList(draft.questions_for_staff).map((q, i) => <li key={i}>{show(q)}</li>)}</ul>
        )}
      </Field>
    </div>
  );
}

function DecisionPanel({ detail, labels, onSaved }) {
  const [decision, setDecision] = useState("");
  const [reason, setReason] = useState("");
  const [note, setNote] = useState("");
  const [reviewer, setReviewer] = useState(localStorage.getItem("reviewer") ?? "");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  async function submit(event) {
    event.preventDefault();
    setError(""); setMessage("");
    // Same checks as the server; the server checks again, so these are only for quick feedback.
    if (!decision) return setError("Choose a decision.");
    if (decision === "decline" && !reason.trim()) return setError("A decline needs a reason.");
    if (!reviewer.trim()) return setError("Please give your name.");
    setSaving(true);
    try {
      const history = await postJSON(`/api/applications/${encodeURIComponent(detail.application_id)}/decisions`,
                                     { decision, reason, note, reviewer });
      localStorage.setItem("reviewer", reviewer.trim()); // remember the name for the next one
      onSaved(history);
      setDecision(""); setReason(""); setNote("");
      setMessage("Decision recorded.");
    } catch (e) {
      setError(e.message);
    } finally {
      setSaving(false);
    }
  }

  const current = detail.current_decision;
  return (
    <div className="panel decision">
      <h3>Your decision</h3>
      <p>
        Current: <DecisionBadge decision={current?.decision} labels={labels} />
        {current && <span className="muted small"> by {current.reviewer}, {new Date(current.decided_at).toLocaleString()}</span>}
      </p>

      <form onSubmit={submit}>
        <fieldset>
          <legend>{current ? "Change the decision" : "Record a decision"}</legend>
          {Object.entries(labels).map(([key, label]) => (
            <label key={key} className="choice">
              <input type="radio" name="decision" value={key} checked={decision === key}
                     onChange={() => setDecision(key)} />
              {label}{key === "decline" && " (with a reason)"}
            </label>
          ))}
        </fieldset>
        <label className="block">
          Reason {decision === "decline" ? <b>(required)</b> : <span className="muted">(optional)</span>}
          <textarea value={reason} onChange={(e) => setReason(e.target.value)} rows={2} maxLength={2000} />
        </label>
        <label className="block">
          Note <span className="muted">(optional, e.g. what to ask, which areas)</span>
          <textarea value={note} onChange={(e) => setNote(e.target.value)} rows={2} maxLength={2000} />
        </label>
        <label className="block">
          Your name
          <input value={reviewer} onChange={(e) => setReviewer(e.target.value)} maxLength={100} />
        </label>
        <button type="submit" className="button" disabled={saving}>{saving ? "Saving…" : "Record decision"}</button>
        {error && <p className="error">{error}</p>}
        {message && <p className="ok">{message}</p>}
      </form>

      <h4>History</h4>
      {detail.decisions.length === 0 ? <p className="muted">No decisions yet.</p> : (
        <ol className="history" reversed>
          {[...detail.decisions].reverse().map((row) => (
            <li key={row.id}>
              <DecisionBadge decision={row.decision} labels={labels} />{" "}
              <span className="muted small">by {row.reviewer}, {new Date(row.decided_at).toLocaleString()}</span>
              {row.reason && <div>Reason: {row.reason}</div>}
              {row.note && <div>Note: {row.note}</div>}
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}
