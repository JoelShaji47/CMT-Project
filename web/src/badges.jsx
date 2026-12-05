// Small coloured labels and the initials avatar, used on several screens.
import Icon from "./icons.jsx";

const RESULT_ICON = { pass: "check", fail: "x", unclear: "help", none: "minus" };

export function ResultBadge({ result }) {
  // pass / fail / unclear (or "none" when there are no checks)
  return (
    <span className={`pill result-${result}`}>
      <Icon name={RESULT_ICON[result] ?? "minus"} size={12} />
      {result}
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
  return <span className="pill pill-warn"><Icon name="eye" size={12} />Read original</span>;
}

export function Chips({ items, kind = "" }) {
  if (!items || items.length === 0) return <span className="muted">—</span>;
  return <span className="chips">{items.map((item) => <span key={item} className={`chip ${kind}`}>{item}</span>)}</span>;
}

// Initials in a coloured circle. The colour comes from the name, so each person keeps theirs.
const COLORS = ["#6366f1", "#0ea5e9", "#14b8a6", "#f59e0b", "#ec4899", "#8b5cf6", "#10b981", "#f97316"];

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
