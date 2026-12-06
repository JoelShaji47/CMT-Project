// One application: what the person wrote, the rule results, the model's draft (read-only),
// and the staff decision with its history.
//
// Safety: applicant text is shown with {value}, which React always displays as plain text.
// So text like <script> or <img onerror=...> (lines 72 and 181 of the data) is shown, never run.
// This file never uses dangerouslySetInnerHTML.
import { useEffect, useState } from "react";
import { getJSON, postJSON } from "./api.js";
import { Avatar, Chips, DecisionBadge, ResultBadge, ReviewFlag, StatusBadge } from "./badges.jsx";
import Icon from "./icons.jsx";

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
const when = (iso) => { const d = new Date(iso); return isNaN(d) ? show(iso) : d.toLocaleString(); };

export default function ApplicationDetail({ id, summary, listIds }) {
  const [detail, setDetail] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    setDetail(null); setError("");
    getJSON(`/api/applications/${encodeURIComponent(id)}`).then(setDetail).catch((e) => setError(e.message));
  }, [id]);

  // Previous / next through the list as it was filtered.
  const index = listIds.indexOf(id);
  const go = (otherId) => { window.location.hash = `#/app/${encodeURIComponent(otherId)}`; };

  const nav = (
    <div className="detail-nav">
      <a href="#/" className="btn btn-ghost"><Icon name="back" /> All applications</a>
      {index >= 0 && (
        <div className="pager">
          <span className="muted">{index + 1} of {listIds.length}</span>
          <button type="button" className="btn btn-icon" disabled={index === 0} onClick={() => go(listIds[index - 1])}
                  aria-label="Previous application"><Icon name="left" /></button>
          <button type="button" className="btn btn-icon" disabled={index === listIds.length - 1}
                  onClick={() => go(listIds[index + 1])} aria-label="Next application"><Icon name="right" /></button>
        </div>
      )}
    </div>
  );

  if (error) return <section>{nav}<div className="banner banner-error"><Icon name="alert" /> {error}</div></section>;
  if (!detail) return <section>{nav}<div className="card loading">Loading…</div></section>;

  const application = detail.application;
  const applicant = asObject(application?.applicant);
  const name = application ? show(applicant.name) : "Unknown applicant";
  return (
    <section>
      {nav}
      <div className="card hero">
        <Avatar name={name} size={56} />
        <div className="hero-main">
          <h1 className="hero-name">{name}</h1>
          <div className="hero-meta">
            <span className="chip chip-mono">{detail.application_id}</span>
            {application && <span>{show(application.channel)}</span>}
            {application && <span>Submitted {when(application.submitted_at)}</span>}
            {detail.replaced.length > 0 && <span>Replaces {detail.replaced.join(", ")}</span>}
          </div>
        </div>
        <div className="hero-side">
          <div>
            <span className="hero-side-label">Rule status</span>
            <StatusBadge status={detail.status} labels={summary.statuses} />
          </div>
          <div>
            <span className="hero-side-label">Decision</span>
            <DecisionBadge decision={detail.current_decision?.decision} labels={summary.decisions} />
          </div>
        </div>
        <div className="hero-areas">
          {Object.entries(detail.area_status).map(([areaId, status]) => (
            <span key={areaId} className={`area-pill area-${status}`}>
              <span className={`dot dot-${status}`} />
              <b>{detail.areas[areaId] ?? areaId}</b> {summary.statuses[status] ?? status}
            </span>
          ))}
          {detail.draft.needs_review && <ReviewFlag />}
        </div>
      </div>

      <div className="detail-layout">
        <div className="detail-main">
          <div className="pair">
            <ApplicationCard application={application} />
            <DraftCard draft={detail.draft} />
          </div>
          <RulesCard checks={detail.rule_checks} areas={detail.areas} areaStatus={detail.area_status}
                     labels={summary.statuses} />
        </div>
        <aside className="detail-aside">
          <DecisionCard detail={detail} labels={summary.decisions}
                        onSaved={(history) => setDetail({ ...detail, decisions: history, current_decision: history.at(-1) })} />
        </aside>
      </div>
    </section>
  );
}

function Row({ label, children }) {
  return (
    <div className="kv">
      <div className="kv-label">{label}</div>
      <div className="kv-value">{children}</div>
    </div>
  );
}

function ApplicationCard({ application }) {
  if (!application) {
    return (
      <div className="card">
        <div className="card-head"><h2><Icon name="file" /> Application</h2></div>
        <p className="muted">The original application was not found (input folder missing).</p>
      </div>
    );
  }
  const applicant = asObject(application.applicant);
  const guardian = application.guardian;
  const availability = asObject(application.availability);
  const emergency = asObject(application.emergency_contact);
  return (
    <div className="card">
      <div className="card-head">
        <h2><Icon name="file" /> Application</h2>
        <span className="card-hint">What the applicant wrote</span>
      </div>

      <div className="text-block">
        <div className="text-label">Experience</div>
        <p className="text">{show(application.experience)}</p>
      </div>
      <div className="text-block">
        <div className="text-label">Project idea</div>
        <p className="text">{show(application.project_idea)}</p>
      </div>

      <div className="kv-grid">
        <Row label="Requested areas"><Chips items={asList(application.requested_areas).map(show)} /></Row>
        <Row label="Email">{show(applicant.email)}</Row>
        <Row label="Phone">{show(applicant.phone)}</Row>
        <Row label="Date of birth">
          {show(applicant.date_of_birth)}
          {applicant.stated_age !== undefined && <span className="muted"> · says {show(applicant.stated_age)}</span>}
        </Row>
        <Row label="Guardian">
          {guardian && typeof guardian === "object" && !Array.isArray(guardian)
            ? Object.values(guardian).map(show).join(" · ")
            : show(guardian)}
        </Row>
        <Row label="Emergency contact">
          {[emergency.name, emergency.phone, emergency.relationship].map(show).join(" · ")}
        </Row>
        <Row label="Inductions done">
          {asList(application.inductions).length === 0 ? <span className="muted">None</span> : (
            <span className="chips">
              {asList(application.inductions).map((ind, i) => (
                <span key={i} className="chip">{show(asObject(ind).induction)} · {show(asObject(ind).completed_on)}</span>
              ))}
            </span>
          )}
        </Row>
        <Row label="Availability">
          <div className="muted small">Time zone: {show(availability.timezone)}</div>
          <span className="chips">
            {asList(availability.windows).map((w, i) => {
              const win = asObject(w);
              return <span key={i} className="chip"><Icon name="clock" size={12} /> {show(win.day)} {show(win.from)}–{show(win.to)}</span>;
            })}
          </span>
          {availability.notes && <p className="text small">“{show(availability.notes)}”</p>}
        </Row>
      </div>
    </div>
  );
}

function RulesCard({ checks, areas, areaStatus, labels }) {
  // Group the rows by area, keeping the pipeline's order.
  const byArea = {};
  for (const check of checks) (byArea[check.area_id] ??= []).push(check);
  return (
    <div className="card">
      <div className="card-head">
        <h2><Icon name="shield" /> Rule checks</h2>
        <span className="card-hint">Checked by code, not by the model · results as in rule_checks.csv</span>
      </div>
      {checks.length === 0 && <p className="muted">No rule checks.</p>}
      {Object.entries(byArea).map(([areaId, rows]) => (
        <div key={areaId} className="area">
          <div className="area-head">
            <span className="area-name">{areas[areaId] ?? areaId}</span>
            <span className="chip chip-mono">{areaId}</span>
            <span className="area-status"><StatusBadge status={areaStatus[areaId] ?? "none"} labels={labels} /></span>
          </div>
          {rows.map((row) => (
            <div key={row.check} className={`check-row check-${row.result}`}>
              <ResultBadge result={row.result} />
              <span className="check-name">{row.check.replace("_", " ")}</span>
              <span className="check-detail">
                {row.detail}
                {row.check === "induction" && row.result === "fail" && <span className="hint">needs booking</span>}
              </span>
            </div>
          ))}
        </div>
      ))}
    </div>
  );
}

function DraftCard({ draft }) {
  const writer = draft.drafted_by === "llm" ? draft.model
    : draft.drafted_by === "offline-fallback" ? "offline drafter (the model failed for this one)"
    : "offline drafter (no model)";
  return (
    <div className="card draft">
      <div className="draft-top">
        <span className="draft-label"><Icon name="sparkles" size={14} /> AI draft</span>
        <span className="draft-note">A suggestion only, not a decision</span>
      </div>
      <p className="muted small">Written by {writer}. Check it against the application.</p>

      {draft.needs_review && (
        <div className="callout">
          <Icon name="eye" size={18} />
          <div>
            <strong>Read the original text yourself</strong>
            <ul>{asList(draft.review_reasons).map((r, i) => <li key={i}>{show(r)}</li>)}</ul>
          </div>
        </div>
      )}

      <p className="draft-summary">{show(draft.summary)}</p>

      <div className="draft-section">
        <div className="text-label">Tags</div>
        <Chips items={asList(draft.tags)} kind="chip-tag" />
      </div>
      {asList(draft.suggested_areas).length > 0 && (
        <div className="draft-section">
          <div className="text-label">Suggested areas</div>
          {asList(draft.suggested_areas).map((s, i) => (
            <div key={i} className="suggest"><span className="chip chip-mono">{show(s.area_id)}</span> {show(s.reason)}</div>
          ))}
        </div>
      )}
      {asList(draft.evidence).length > 0 && (
        <div className="draft-section">
          <div className="text-label">Evidence · exact quotes</div>
          {asList(draft.evidence).map((e, i) => (
            <blockquote key={i}>
              <Icon name="quote" size={12} className="quote-icon" />
              {show(e.quote)}
              <span className="quote-field">{show(e.field)}</span>
            </blockquote>
          ))}
        </div>
      )}
      {asList(draft.questions_for_staff).length > 0 && (
        <div className="draft-section">
          <div className="text-label">Questions for staff</div>
          <ul className="questions">{asList(draft.questions_for_staff).map((q, i) => <li key={i}>{show(q)}</li>)}</ul>
        </div>
      )}
    </div>
  );
}

const OPTION_ICON = { book_induction: "check", ask_for_info: "help", decline: "x" };

function DecisionCard({ detail, labels, onSaved }) {
  const [decision, setDecision] = useState("");
  const [reason, setReason] = useState("");
  const [note, setNote] = useState("");
  const [reviewer, setReviewer] = useState(localStorage.getItem("reviewer") ?? "");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  // A different application: start with an empty form.
  useEffect(() => { setDecision(""); setReason(""); setNote(""); setMessage(""); setError(""); }, [detail.application_id]);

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
    <div className="card decision-card">
      <div className="card-head">
        <h2><Icon name="user" /> Your decision</h2>
        {current && <span className="card-hint">Changing it keeps the history</span>}
      </div>

      <form onSubmit={submit}>
        <div className="options" role="radiogroup" aria-label="Decision">
          {Object.entries(labels).map(([key, label]) => (
            <label key={key} className={`option option-${key}${decision === key ? " selected" : ""}`}>
              <input type="radio" name="decision" value={key} checked={decision === key} onChange={() => setDecision(key)} />
              <span className="option-icon"><Icon name={OPTION_ICON[key]} size={18} /></span>
              <span className="option-label">{label}</span>
              {key === "decline" && <span className="option-sub">with a reason</span>}
            </label>
          ))}
        </div>

        <label className="field">
          <span>Reason {decision === "decline" ? <b className="req">required</b> : <span className="muted">optional</span>}</span>
          <textarea value={reason} onChange={(e) => setReason(e.target.value)} rows={2} maxLength={2000}
                    placeholder={decision === "decline" ? "Why is this application declined?" : ""} />
        </label>
        <label className="field">
          <span>Note <span className="muted">optional · e.g. what to ask, which areas</span></span>
          <textarea value={note} onChange={(e) => setNote(e.target.value)} rows={2} maxLength={2000} />
        </label>
        <div className="submit-row">
          <label className="field field-inline">
            <span>Your name</span>
            <input value={reviewer} onChange={(e) => setReviewer(e.target.value)} maxLength={100} placeholder="e.g. Asha" />
          </label>
          <button type="submit" className="btn btn-primary btn-lg" disabled={saving}>
            {saving ? "Saving…" : current ? "Change decision" : "Record decision"}
          </button>
        </div>
        {error && <div className="banner banner-error"><Icon name="alert" /> {error}</div>}
        {message && <div className="banner banner-ok"><Icon name="check" /> {message}</div>}
      </form>

      <div className="history">
        <div className="text-label">History</div>
        {detail.decisions.length === 0 ? <p className="muted small">No decisions yet.</p> : (
          <ol className="timeline">
            {[...detail.decisions].reverse().map((row, i) => (
              <li key={row.id} className={i === 0 ? "latest" : ""}>
                <div className="timeline-top">
                  <DecisionBadge decision={row.decision} labels={labels} />
                  {i === 0 && <span className="current-tag">current</span>}
                </div>
                <div className="muted small">{row.reviewer} · {when(row.decided_at)}</div>
                {row.reason && <div className="small">Reason: {row.reason}</div>}
                {row.note && <div className="small">Note: {row.note}</div>}
              </li>
            ))}
          </ol>
        )}
      </div>
    </div>
  );
}
