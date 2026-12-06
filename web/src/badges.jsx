// Small coloured labels and the initials avatar, used on several screens.
import Icon from "./icons.jsx";

// Raw words from the data as readable text: "3d_printing" -> "3D printing",
// "project_idea" -> "Project idea", "web" -> "Web".
export function nice(word) {
  const text = String(word ?? "").replace(/_/g, " ").replace(/^3d(?= |$)/i, "3D").trim();
  return text.charAt(0).toUpperCase() + text.slice(1);
}

// The application's overall status (worked out by the server from the rule checks).
const STATUS_ICON = { blocked: "ban", unclear: "help", needs_induction: "calendar", ready: "check", none: "minus" };

export function StatusBadge({ status, labels }) {
  return (
    <span className={`pill status-${status}`}>
      <Icon name={STATUS_ICON[status] ?? "minus"} size={12} />
      {labels?.[status] ?? status}
    </span>
  );
}

// One rule check's result, in the spec's own words: pass / fail / unclear.
const RESULT_ICON = { pass: "check", fail: "x", unclear: "help" };

export function ResultBadge({ result }) {
  return (
    <span className={`result result-${result}`}>
      <Icon name={RESULT_ICON[result] ?? "minus"} size={12} />
      {nice(result)}
    </span>
  );
}

const DECISION_ICON = { book_induction: "check", ask_for_info: "help", decline: "x" };

export function DecisionBadge({ decision, labels }) {
  if (!decision) return <span className="pill pill-muted">Not decided</span>;
  return (
    <span className={`pill decision-${decision}`}>
      <Icon name={DECISION_ICON[decision] ?? "check"} size={12} />
      {labels[decision] ?? decision}
    </span>
  );
}

export function ReviewFlag() {
  return (
    <span className="flag" title="The draft says a person should read the original text">
      <Icon name="eye" size={13} />Read original
    </span>
  );
}

// A list of small rounded labels. With max, extra items collapse into "+N".
export function Chips({ items, kind = "", max }) {
  if (!items || items.length === 0) return <span className="muted">—</span>;
  const shown = max ? items.slice(0, max) : items;
  return (
    <span className="chips">
      {shown.map((item) => <span key={item} className={`chip ${kind}`}>{item}</span>)}
      {shown.length < items.length && <span className="chip chip-more">+{items.length - shown.length}</span>}
    </span>
  );
}

// Initials in a coloured circle. The colour comes from the name, so each person keeps theirs.
// Symbols are removed first, so a name like "Hema <script>" gives "HS", never markup.
const COLORS = ["#7c5cff", "#0e9384", "#2e90fa", "#c08a2d", "#e04f88", "#12b76a", "#ef6820", "#6172f3"];

export function Avatar({ name, size = 36 }) {
  const words = String(name || "?").replace(/[^\p{L}\p{N} ]/gu, " ").trim().split(/\s+/);
  const initials = ((words[0]?.[0] ?? "?") + (words.length > 1 ? words.at(-1)[0] : "")).toUpperCase();
  let hash = 0;
  for (const ch of String(name)) hash = (hash * 31 + ch.codePointAt(0)) % 997;
  return (
    <span className="avatar" style={{ width: size, height: size, fontSize: size * 0.38, background: COLORS[hash % COLORS.length] }}>
      {initials}
    </span>
  );
}
